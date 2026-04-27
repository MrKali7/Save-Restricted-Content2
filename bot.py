from pyrogram import Client
from config import API_ID, API_HASH, BOT_TOKEN
from anti_ban import user_pool
import config  # to set BOT_USERNAME

class Bot(Client):

    def __init__(self):
        super().__init__(
            "Bot login",
            api_id=API_ID,
            api_hash=API_HASH,
            bot_token=BOT_TOKEN,
            plugins=dict(root="plugins"),
            workers=50,
            sleep_threshold=10
        )

    async def start(self):
        await super().start()
        me = await self.get_me()
        config.BOT_USERNAME = me.username
        print(f"Bot started as @{me.username}")

        await user_pool.start_cleanup()
        print('Bot Started')

    async def stop(self, *args):
        await user_pool.disconnect_all()
        await super().stop()
        print('Bot Stopped Bye')

if __name__ == "__main__":
    Bot().run()
