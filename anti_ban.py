import asyncio
import random
import time
from pyrogram import Client
from pyrogram.errors import FloodWait
from config import API_ID, API_HASH

# ---------- Global FIFO Queue with Human Delays ----------
class TaskQueue:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.processing = False

    async def add(self, coro):
        await self.queue.put(coro)
        if not self.processing:
            asyncio.create_task(self._worker())

    async def _worker(self):
        self.processing = True
        while not self.queue.empty():
            coro = await self.queue.get()
            try:
                # Pre-request waiting: simulate "reading" time (1–3 sec)
                await asyncio.sleep(random.uniform(1, 3))
                await coro
            except Exception as e:
                print(f"Queue task failed: {e}")
            finally:
                # Random gap between consecutive tasks (3–9 sec)
                await asyncio.sleep(random.uniform(3, 9))
        self.processing = False

task_queue = TaskQueue()

# ---------- FloodWait Retry Decorator ----------
def retry_on_floodwait(func):
    async def wrapper(*args, **kwargs):
        while True:
            try:
                return await func(*args, **kwargs)
            except FloodWait as e:
                print(f"FloodWait: sleeping {e.value} seconds")
                await asyncio.sleep(e.value)
    return wrapper

# ---------- User Client Pool with Idle Disconnect ----------
class UserClientPool:
    def __init__(self):
        self.clients = {}          # user_id -> {'client': Client, 'last_used': timestamp}
        self.cleanup_task = None

    async def start_cleanup(self):
        async def cleanup():
            while True:
                await asyncio.sleep(60)        # check every minute
                now = time.time()
                for uid, data in list(self.clients.items()):
                    if now - data['last_used'] > 1800:   # 30 minutes idle
                        await data['client'].disconnect()
                        del self.clients[uid]
                        print(f"Idle client for user {uid} disconnected")
        self.cleanup_task = asyncio.create_task(cleanup())

    async def get_client(self, user_id, session_string):
        """Return an already connected user client, reusing if possible."""
        now = time.time()
        if user_id in self.clients:
            data = self.clients[user_id]
            if data['client'].is_connected:
                data['last_used'] = now
                return data['client']
            else:
                del self.clients[user_id]

        # Create and start a new client (one‑time login, stays connected)
        client = Client(
            f"user_{user_id}",
            api_id=API_ID,
            api_hash=API_HASH,
            session_string=session_string,
            in_memory=True
        )
        await client.start()
        self.clients[user_id] = {'client': client, 'last_used': now}
        print(f"User client {user_id} started")
        return client

    async def disconnect_all(self):
        for data in self.clients.values():
            await data['client'].disconnect()
        self.clients.clear()

user_pool = UserClientPool()