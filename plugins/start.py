import os
import asyncio
import random
import time
from datetime import timedelta

import pyrogram
from pyrogram import Client, filters, enums
from pyrogram.errors import (
    FloodWait, UserIsBlocked, InputUserDeactivated,
    UserAlreadyParticipant, InviteHashExpired, UsernameNotOccupied,
    ChannelPrivate, ChatAdminRequired, UserNotParticipant,
    AuthKeyUnregistered, SessionRevoked, PeerIdInvalid,
    UserDeactivatedBan, UserDeactivated
)
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message
from config import API_ID, API_HASH, ERROR_MESSAGE, BOT_USERNAME
from database.db import db
from plugins.strings import HELP_TXT
from anti_ban import task_queue, user_pool, retry_on_floodwait

class batch_temp(object):
    IS_BATCH = {}

# ---------- Human-like delay simulator ----------
def human_delay(index: int, total: int) -> float:
    """
    Returns a delay in seconds that mimics natural fatigue.
    - Early messages: 1.5 – 4.5 sec
    - After 20%: 2.5 – 6.5 sec
    - After 60%: 3.5 – 8.5 sec
    - Occasionally (15% chance) add zero extra delay (“quick tap”).
    """
    if total <= 0:
        base = 3.0
    else:
        progress = index / total
        if progress < 0.2:
            base = random.uniform(1.5, 4.5)
        elif progress < 0.6:
            base = random.uniform(2.5, 6.5)
        else:
            base = random.uniform(3.5, 8.5)

    # 15% chance to act like a fast reader (skip extra delay)
    if random.random() < 0.15:
        base = random.uniform(0.5, 2.0)
    return base

# ---------- Friendly error messages ----------
ERROR_MESSAGES = {
    UserNotParticipant: "You (the user account) must **join the chat/channel** first before fetching messages.",
    ChannelPrivate: "This channel/group is **private** and the user account doesn’t have access.",
    ChatAdminRequired: "The user account needs **admin rights** in the chat to do this.",
    PeerIdInvalid: "Invalid chat ID. The user account may not know this chat yet.",
    InviteHashExpired: "The invite link has expired.",
    UsernameNotOccupied: "The username doesn’t exist.",
    UserDeactivatedBan: "The user account has been **banned/deactivated**.",
    UserDeactivated: "The user account has been **deactivated**.",
    AuthKeyUnregistered: "Session no longer valid (auth key revoked). Please /logout and /login again.",
    SessionRevoked: "Session was revoked. Please /logout and /login again.",
    FloodWait: None,  # handled by retry_on_floodwait
}

def get_friendly_error(error: Exception) -> str:
    """Return a user‑friendly message for known errors, or a generic one."""
    for err_type, msg in ERROR_MESSAGES.items():
        if isinstance(error, err_type):
            return msg if msg else str(error)
    return f"Unexpected error: {error}"

# ---------- Progress helpers (unchanged) ----------
async def downstatus(client, statusfile, message, chat):
    while True:
        if os.path.exists(statusfile):
            break
        await asyncio.sleep(3)
    while os.path.exists(statusfile):
        with open(statusfile, "r") as downread:
            txt = downread.read()
        try:
            await client.edit_message_text(chat, message.id, f"**Downloaded:** **{txt}**")
            await asyncio.sleep(10)
        except:
            await asyncio.sleep(5)

async def upstatus(client, statusfile, message, chat):
    while True:
        if os.path.exists(statusfile):
            break
        await asyncio.sleep(3)
    while os.path.exists(statusfile):
        with open(statusfile, "r") as upread:
            txt = upread.read()
        try:
            await client.edit_message_text(chat, message.id, f"**Uploaded:** **{txt}**")
            await asyncio.sleep(10)
        except:
            await asyncio.sleep(5)

def progress(current, total, message, type):
    with open(f'{message.id}{type}status.txt', "w") as fileup:
        fileup.write(f"{current * 100 / total:.1f}%")

# ---------- Link Parser (unchanged) ----------
def parse_link(text, bot_username):
    text = text.strip()
    if all(c.isdigit() or c == '-' for c in text):
        parts = text.split('-')
        if len(parts) == 1:
            msg_id = int(parts[0])
            return {
                'type': 'bot',
                'chat': bot_username,
                'from_id': msg_id,
                'to_id': msg_id
            }
        elif len(parts) == 2:
            return {
                'type': 'bot',
                'chat': bot_username,
                'from_id': int(parts[0].strip()),
                'to_id': int(parts[1].strip())
            }
        return None
    if not text.startswith("https://t.me/"):
        return None
    datas = text.split("/")
    if len(datas) < 5:
        return None
    temp = datas[-1].replace("?single","").split("-")
    from_id = int(temp[0].strip())
    to_id = int(temp[1].strip()) if len(temp) > 1 else from_id
    if "/c/" in text:
        chat_id = int("-100" + datas[4])
        return {'type': 'private', 'chat': chat_id, 'from_id': from_id, 'to_id': to_id}
    elif "/b/" in text:
        username = datas[4]
        return {'type': 'bot', 'chat': username, 'from_id': from_id, 'to_id': to_id}
    else:
        username = datas[3]
        return {'type': 'public', 'chat': username, 'from_id': from_id, 'to_id': to_id}

# ---------- Media type detector (unchanged) ----------
def get_message_type(msg: pyrogram.types.messages_and_media.message.Message):
    try:
        msg.document.file_id
        return "Document"
    except:
        pass
    try:
        msg.video.file_id
        return "Video"
    except:
        pass
    try:
        msg.animation.file_id
        return "Animation"
    except:
        pass
    try:
        msg.sticker.file_id
        return "Sticker"
    except:
        pass
    try:
        msg.voice.file_id
        return "Voice"
    except:
        pass
    try:
        msg.audio.file_id
        return "Audio"
    except:
        pass
    try:
        msg.photo.file_id
        return "Photo"
    except:
        pass
    try:
        msg.text
        return "Text"
    except:
        pass

# ---------- /start, /help, /cancel (unchanged) ----------
@Client.on_message(filters.command(["start"]))
async def send_start(client: Client, message: Message):
    if not await db.is_user_exist(message.from_user.id):
        await db.add_user(message.from_user.id, message.from_user.first_name)
    buttons = [[
        InlineKeyboardButton("❣️ Developer", url = "https://t.me/x")
    ],[
        InlineKeyboardButton('🔍 sᴜᴘᴘᴏʀᴛ ɢʀᴏᴜᴘ', url='https://t.me/x'),
        InlineKeyboardButton('🤖 ᴜᴘᴅᴀᴛᴇ ᴄʜᴀɴɴᴇʟ', url='https://t.me/x')
    ]]
    reply_markup = InlineKeyboardMarkup(buttons)
    await client.send_message(
        chat_id=message.chat.id,
        text=f"<b>👋 Hi {message.from_user.mention}, I am Save Restricted Content Bot, I can send you restricted content by its post link.\n\nFor downloading restricted content /login first.\n\nKnow how to use bot by - /help</b>",
        reply_markup=reply_markup,
        reply_to_message_id=message.id
    )

@Client.on_message(filters.command(["help"]))
async def send_help(client: Client, message: Message):
    await client.send_message(
        chat_id=message.chat.id,
        text=f"{HELP_TXT}\n\n<b>💡 New:</b> For bot chats, just send a number! Example: <code>1234</code> or <code>100-200</code>"
    )

@Client.on_message(filters.command(["cancel"]))
async def send_cancel(client: Client, message: Message):
    batch_temp.IS_BATCH[message.from_user.id] = True
    await client.send_message(chat_id=message.chat.id, text="**Batch Successfully Cancelled.**")

# ---------- Main message handler ----------
@Client.on_message(filters.text & filters.private)
async def save(client: Client, message: Message):
    link_info = parse_link(message.text, BOT_USERNAME)
    if link_info is None:
        return
    if batch_temp.IS_BATCH.get(message.from_user.id) == False:
        return await message.reply_text(
            "**One Task Is Already Processing. Wait For Complete It. "
            "If You Want To Cancel This Task Then Use - /cancel**"
        )
    user_data = await db.get_session(message.from_user.id)
    if user_data is None:
        await message.reply("**For Downloading Restricted Content You Have To /login First.**")
        return
    await task_queue.add(process_links(client, message, user_data, link_info))

async def process_links(client, message, user_data, link_info):
    chat = link_info['chat']
    from_id = link_info['from_id']
    to_id = link_info['to_id']
    total = to_id - from_id + 1

    batch_temp.IS_BATCH[message.from_user.id] = False

    # --- Status message with ETA ---
    start_time = time.time()
    status_msg = await client.send_message(
        message.chat.id,
        f"📦 **Batch started**\n"
        f"Messages: {from_id} → {to_id} ({total} total)\n"
        f"Current: 0/{total}\n"
        f"Elapsed: 0s\n"
        f"ETA: calculating...",
        reply_to_message_id=message.id
    )

    success = failed = 0
    last_update = start_time

    try:
        acc = await user_pool.get_client(message.from_user.id, user_data)
    except Exception as e:
        batch_temp.IS_BATCH[message.from_user.id] = True
        await message.reply(f"**Login failed: {e}**\nPlease /logout and /login again.")
        return

    for idx, msgid in enumerate(range(from_id, to_id + 1), start=1):
        if batch_temp.IS_BATCH.get(message.from_user.id):
            break

        # Human‑like pre‑fetch delay (simulates reading/thinking)
        await asyncio.sleep(random.uniform(1, 3))

        try:
            await handle_single_message(client, acc, message, chat, msgid, link_info['type'])
            success += 1
        except Exception as e:
            failed += 1
            friendly = get_friendly_error(e)
            if ERROR_MESSAGE:
                await client.send_message(
                    message.chat.id,
                    f"❌ **Message {msgid} failed:** {friendly}",
                    reply_to_message_id=message.id
                )

        # Update status every 2 seconds or every 5 messages (whichever sooner)
        now = time.time()
        if now - last_update > 2 or idx % 5 == 0 or idx == total:
            elapsed = int(now - start_time)
            if idx > 0:
                avg = elapsed / idx
                remaining = int(avg * (total - idx))
                eta_str = str(timedelta(seconds=remaining))
            else:
                eta_str = "calculating..."
            await client.edit_message_text(
                message.chat.id,
                status_msg.id,
                f"📦 **Batch in progress**\n"
                f"Range: {from_id} → {to_id} ({total})\n"
                f"Processed: {idx}/{total}\n"
                f"✅ Success: {success}  ❌ Failed: {failed}\n"
                f"⏱️ Elapsed: {timedelta(seconds=elapsed)}\n"
                f"⏳ ETA: {eta_str}"
            )
            last_update = now

        # Human‑like fatigue delay between messages
        delay = human_delay(idx, total)
        await asyncio.sleep(delay)

    # Final update
    total_time = int(time.time() - start_time)
    await client.edit_message_text(
        message.chat.id,
        status_msg.id,
        f"✅ **Batch completed**\n"
        f"Range: {from_id} → {to_id} ({total})\n"
        f"Total time: {timedelta(seconds=total_time)}\n"
        f"✅ Success: {success}  ❌ Failed: {failed}"
    )
    batch_temp.IS_BATCH[message.from_user.id] = True

async def handle_single_message(client, acc, message, chat, msgid: int, link_type: str):
    @retry_on_floodwait
    async def fetch_msg():
        if link_type == 'private':
            return await acc.get_messages(chat, msgid)
        else:
            return await acc.get_messages(chat, msgid)

    msg = await fetch_msg()
    if msg.empty:
        return

    msg_type = get_message_type(msg)
    if not msg_type:
        return

    if msg_type == "Text":
        @retry_on_floodwait
        async def send_text():
            await client.send_message(
                message.chat.id,
                msg.text,
                entities=msg.entities,
                reply_to_message_id=message.id,
                parse_mode=enums.ParseMode.HTML
            )
        await send_text()
        return

    smsg = await client.send_message(message.chat.id, '**Downloading**', reply_to_message_id=message.id)
    asyncio.create_task(downstatus(client, f'{message.id}downstatus.txt', smsg, message.chat.id))

    @retry_on_floodwait
    async def download_media():
        return await acc.download_media(msg, progress=progress, progress_args=[message, "down"])

    file = None
    try:
        file = await download_media()
    except Exception as e:
        if ERROR_MESSAGE:
            friendly = get_friendly_error(e)
            await client.send_message(message.chat.id, f"Download error: {friendly}")
        await smsg.delete()
        return
    finally:
        if os.path.exists(f'{message.id}downstatus.txt'):
            os.remove(f'{message.id}downstatus.txt')

    if batch_temp.IS_BATCH.get(message.from_user.id):
        return

    asyncio.create_task(upstatus(client, f'{message.id}upstatus.txt', smsg, message.chat.id))
    await asyncio.sleep(random.uniform(1, 3))

    caption = msg.caption or None
    chat_id = message.chat.id

    @retry_on_floodwait
    async def send_document():
        ph_path = None
        try:
            if msg.document and msg.document.thumbs:
                ph_path = await acc.download_media(msg.document.thumbs[0].file_id)
        except:
            pass
        try:
            await client.send_document(
                chat_id, file, thumb=ph_path, caption=caption,
                reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML,
                progress=progress, progress_args=[message, "up"]
            )
        finally:
            if ph_path and os.path.exists(ph_path):
                os.remove(ph_path)

    @retry_on_floodwait
    async def send_video():
        ph_path = None
        try:
            if msg.video and msg.video.thumbs:
                ph_path = await acc.download_media(msg.video.thumbs[0].file_id)
        except:
            pass
        try:
            await client.send_video(
                chat_id, file, duration=msg.video.duration,
                width=msg.video.width, height=msg.video.height,
                thumb=ph_path, caption=caption,
                reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML,
                progress=progress, progress_args=[message, "up"]
            )
        finally:
            if ph_path and os.path.exists(ph_path):
                os.remove(ph_path)

    @retry_on_floodwait
    async def send_animation():
        await client.send_animation(
            chat_id, file, reply_to_message_id=message.id,
            parse_mode=enums.ParseMode.HTML
        )

    @retry_on_floodwait
    async def send_sticker():
        await client.send_sticker(chat_id, file, reply_to_message_id=message.id)

    @retry_on_floodwait
    async def send_voice():
        await client.send_voice(
            chat_id, file, caption=caption,
            caption_entities=msg.caption_entities,
            reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML,
            progress=progress, progress_args=[message, "up"]
        )

    @retry_on_floodwait
    async def send_audio():
        ph_path = None
        try:
            if msg.audio and msg.audio.thumbs:
                ph_path = await acc.download_media(msg.audio.thumbs[0].file_id)
        except:
            pass
        try:
            await client.send_audio(
                chat_id, file, thumb=ph_path, caption=caption,
                reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML,
                progress=progress, progress_args=[message, "up"]
            )
        finally:
            if ph_path and os.path.exists(ph_path):
                os.remove(ph_path)

    @retry_on_floodwait
    async def send_photo():
        await client.send_photo(
            chat_id, file, caption=caption,
            reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML
        )

    if msg_type == "Document":
        await send_document()
    elif msg_type == "Video":
        await send_video()
    elif msg_type == "Animation":
        await send_animation()
    elif msg_type == "Sticker":
        await send_sticker()
    elif msg_type == "Voice":
        await send_voice()
    elif msg_type == "Audio":
        await send_audio()
    elif msg_type == "Photo":
        await send_photo()

    if os.path.exists(f'{message.id}upstatus.txt'):
        os.remove(f'{message.id}upstatus.txt')
    if file and os.path.exists(file):
        os.remove(file)
    await client.delete_messages(message.chat.id, [smsg.id])
