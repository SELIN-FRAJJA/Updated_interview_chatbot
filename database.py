from pymongo import MongoClient, ASCENDING
from config import settings
from time import monotonic
from threading import Lock


class Database:
    def __init__(self):
        self.client = None
        self.db = None
        self.users_collection = None
        self.resumes_collection = None
        self.is_connected = False

    def connect(self):
        try:
            # Short timeout to quickly check connection
            self.client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=3000)
            # Force a call to check connection
            self.client.admin.command("ping")
            self.db = self.client[settings.DATABASE_NAME]
            self.users_collection = self.db["users"]
            self.resumes_collection = self.db["resumes"]

            # Create unique indexes for users
            self.users_collection.create_index([("email", ASCENDING)], unique=True)
            self.users_collection.create_index([("username", ASCENDING)], unique=True)

            self.is_connected = True
            print(f"[MongoDB] Connected successfully to '{settings.DATABASE_NAME}'")
        except Exception:
            self.is_connected = False
            if self.client is not None:
                self.client.close()
            print("MongoDB unavailable. Guest mode enabled.")


db = Database()
retry_at = 0
connection_lock = Lock()


def get_db():
    global retry_at
    if not settings.MONGO_URI:
        return db
    with connection_lock:
        if not db.is_connected and monotonic() >= retry_at:
            db.connect()
            retry_at = monotonic() + 30
    return db
