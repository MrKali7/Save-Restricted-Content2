import os

# Bot token @Botfather
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8679953722:AAGmaBxhr7QmHkYQ15y4qMp8m07UzRXGOKI")

# Your API ID from my.telegram.org
API_ID = int(os.environ.get("API_ID", "39108740"))

# Your API Hash from my.telegram.org
API_HASH = os.environ.get("API_HASH", "be921a2e499ec7d4e010fb3c240af49a")

# Your Owner / Admin Id For Broadcast 
ADMINS = int(os.environ.get("ADMINS", "8719836216"))

# Your Mongodb Database Url
DB_URI = os.environ.get("DB_URI", "mongodb+srv://vodoke5134_db_user:xGvjotAqsb6G2gVw@cluster0.xtr5vct.mongodb.net/?appName=Cluster0")
DB_NAME = os.environ.get("DB_NAME", "Cluster0")

# If You Want Error Message In Your Personal Message Then Turn It True
ERROR_MESSAGE = bool(os.environ.get('ERROR_MESSAGE', True))
BOT_USERNAME = "Testgikhhubot"