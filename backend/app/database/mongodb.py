from typing import Any, Dict, List, Optional
from motor.motor_asyncio import AsyncIOMotorClient
from app.config.settings import get_settings
from app.models.schemas import AccessibilityPreferences, utc_now_iso


class DatabaseManager:
    """
    MongoDB manager with automatic in-memory fallback when MongoDB is unavailable.
    Collections: users, conversations, analyzed_images, documents.
    """

    def __init__(self) -> None:
        self._client: Optional[AsyncIOMotorClient] = None
        self._db = None
        self._connected: bool = False
        # In-memory fallback stores
        self._memory: Dict[str, Dict[str, Dict[str, Any]]] = {
            "users": {},
            "conversations": {},
            "analyzed_images": {},
            "documents": {},
            "uploads": {},
        }

    async def connect(self) -> None:
        settings = get_settings()
        try:
            self._client = AsyncIOMotorClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=8000,
            )
            await self._client.admin.command("ping")
            self._db = self._client[settings.mongodb_db_name]
            self._connected = True
        except Exception:
            self._client = None
            self._db = None
            self._connected = False

    async def disconnect(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None
        self._db = None
        self._connected = False

    @property
    def is_mongodb_connected(self) -> bool:
        return self._connected and self._db is not None

    @property
    def mode(self) -> str:
        return "mongodb" if self.is_mongodb_connected else "in_memory_fallback"

    # --- Generic helpers ---
    async def upsert(self, collection: str, key_field: str, doc: Dict[str, Any]) -> Dict[str, Any]:
        doc_copy = dict(doc)
        key_val = doc_copy[key_field]
        if self.is_mongodb_connected:
            await self._db[collection].update_one(
                {key_field: key_val},
                {"$set": doc_copy},
                upsert=True,
            )
        else:
            self._memory.setdefault(collection, {})[key_val] = doc_copy
        return doc_copy

    async def get_one(self, collection: str, key_field: str, key_val: str) -> Optional[Dict[str, Any]]:
        if self.is_mongodb_connected:
            doc = await self._db[collection].find_one({key_field: key_val}, {"_id": 0})
            return doc
        return self._memory.get(collection, {}).get(key_val)

    async def list_by_user(
        self,
        collection: str,
        user_id: str,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        if self.is_mongodb_connected:
            cursor = (
                self._db[collection]
                .find({"user_id": user_id}, {"_id": 0})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return await cursor.to_list(length=limit)
        items = [
            dict(v)
            for v in self._memory.get(collection, {}).values()
            if v.get("user_id", "default-user") == user_id
        ]
        items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        return items[:limit]

    async def delete_one(self, collection: str, key_field: str, key_val: str) -> bool:
        if self.is_mongodb_connected:
            res = await self._db[collection].delete_one({key_field: key_val})
            return res.deleted_count > 0
        store = self._memory.get(collection, {})
        if key_val in store:
            del store[key_val]
            return True
        return False

    # --- Domain helpers ---
    async def get_user_preferences(self, user_id: str = "default-user") -> Dict[str, Any]:
        user = await self.get_one("users", "user_id", user_id)
        if not user:
            default_prefs = AccessibilityPreferences().model_dump()
            user = {
                "user_id": user_id,
                "name": "VisionMate User",
                "email": "",
                "accessibility_preferences": default_prefs,
                "preferred_language": default_prefs["preferred_language"],
                "timestamp": utc_now_iso(),
            }
            await self.upsert("users", "user_id", user)
        return user

    async def save_user_preferences(
        self,
        user_id: str,
        preferences: AccessibilityPreferences,
        name: Optional[str] = None,
        email: Optional[str] = None,
    ) -> Dict[str, Any]:
        existing = await self.get_user_preferences(user_id)
        existing["accessibility_preferences"] = preferences.model_dump()
        existing["preferred_language"] = preferences.preferred_language
        if name is not None:
            existing["name"] = name
        if email is not None:
            existing["email"] = email
        existing["updated_at"] = utc_now_iso()
        return await self.upsert("users", "user_id", existing)


db_manager = DatabaseManager()
