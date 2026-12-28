import logging
import os
from typing import Any, Dict, List, Optional
import certifi
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from app.config.settings import get_settings
from app.models.schemas import AccessibilityPreferences, utc_now_iso

logger = logging.getLogger("visionmate.db")


class DatabaseManager:
    """
    MongoDB manager with non-destructive initialization.
    In-memory fallback is restricted to test environments when MongoDB is unavailable.
    """

    def __init__(self) -> None:
        self._client: Optional[AsyncIOMotorClient] = None
        self._db = None
        self._connected: bool = False
        self._last_error: Optional[str] = None
        # In-memory fallback stores (test-only)
        self._memory: Dict[str, Dict[str, Dict[str, Any]]] = {
            "auth_accounts": {},
            "auth_sessions": {},
            "activity_sessions": {},
            "users": {},
            "bkt_profiles": {},
            "conversations": {},
            "analyzed_images": {},
            "documents": {},
            "uploads": {},
            "activity_history": {},
        }

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    def _is_test_fallback_allowed(self) -> bool:
        settings = get_settings()
        return bool(settings.allow_in_memory_db or os.getenv("PYTEST_CURRENT_TEST"))

    def ensure_persistent_for_auth(self) -> None:
        """Prevent silent in-memory fallback for user accounts when MongoDB is unavailable."""
        if self.is_mongodb_connected:
            return
        if self._is_test_fallback_allowed():
            return
        raise HTTPException(
            status_code=503,
            detail=(
                "Database service is unavailable. Account registration and sign-in require "
                "a persistent MongoDB connection."
            ),
        )

    async def connect(self) -> None:
        settings = get_settings()
        uri = (settings.mongodb_uri or "").strip()
        if not settings.mongodb_uri_configured:
            self._client = None
            self._db = None
            self._connected = False
            self._last_error = "MONGODB_URI is missing, malformed, or points to localhost in production."
            logger.warning("MongoDB not connected: %s", self._last_error)
            return

        try:
            client_kwargs: Dict[str, Any] = {"serverSelectionTimeoutMS": 8000}
            if uri.startswith("mongodb+srv://") or "tls=true" in uri.lower():
                client_kwargs["tlsCAFile"] = certifi.where()

            self._client = AsyncIOMotorClient(uri, **client_kwargs)
            await self._client.admin.command("ping")
            self._db = self._client[settings.mongodb_db_name]
            self._connected = True
            self._last_error = None
            logger.info("MongoDB connected successfully (db=%s)", settings.mongodb_db_name)
            await self.ensure_indexes()
            await self.quarantine_legacy_records()
        except Exception as exc:
            self._client = None
            self._db = None
            self._connected = False
            self._last_error = f"{type(exc).__name__}: unable to connect to MongoDB"
            logger.error("MongoDB connection failed (%s)", type(exc).__name__)

    async def ensure_indexes(self) -> None:
        if not self.is_mongodb_connected:
            return
        try:
            # Safely inspect for duplicate normalized emails before enforcing unique index
            dup_pipeline = [
                {"$group": {"_id": {"$toLower": "$email"}, "count": {"$sum": 1}}},
                {"$match": {"count": {"$gt": 1}}},
            ]
            dups = await self._db["auth_accounts"].aggregate(dup_pipeline).to_list(length=5)
            if dups:
                logger.warning("Duplicate email records detected in auth_accounts; skipping unique email index until resolved.")
            else:
                await self._db["auth_accounts"].create_index("email", unique=True)
            await self._db["auth_accounts"].create_index("user_id", unique=True)
            try:
                await self._db["auth_accounts"].create_index(
                    "google_sub",
                    unique=True,
                    partialFilterExpression={"google_sub": {"$type": "string"}},
                )
            except Exception:
                logger.warning("Could not create unique google_sub index; check for duplicate linked Google accounts.")
            await self._db["auth_sessions"].create_index("session_id", unique=True)
            await self._db["auth_sessions"].create_index("user_id")
            await self._db["auth_sessions"].create_index("expires_at")
            await self._db["activity_sessions"].create_index("activity_session_id", unique=True)
            await self._db["activity_sessions"].create_index([("user_id", 1), ("created_at", -1)])
            await self._db["users"].create_index("user_id", unique=True)
            await self._db["bkt_profiles"].create_index("user_id", unique=True)
            await self._db["conversations"].create_index("conversation_id", unique=True)
            await self._db["conversations"].create_index([("user_id", 1), ("timestamp", -1)])
            await self._db["conversations"].create_index([("user_id", 1), ("conversation_id", 1)])
            await self._db["analyzed_images"].create_index("image_id", unique=True)
            await self._db["analyzed_images"].create_index([("user_id", 1), ("timestamp", -1)])
            await self._db["documents"].create_index("document_id", unique=True)
            await self._db["documents"].create_index([("user_id", 1), ("timestamp", -1)])
            await self._db["activity_history"].create_index("record_id", unique=True)
            await self._db["activity_history"].create_index([("user_id", 1), ("created_at", -1)])
            await self._db["activity_history"].create_index([("user_id", 1), ("conversation_id", 1)])
            await self._db["activity_history"].create_index([("user_id", 1), ("session_id", 1)])
        except Exception:
            # Index creation errors should not crash startup if an existing index conflicts
            pass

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
            store = self._memory.setdefault(collection, {})
            for existing_key, existing_doc in list(store.items()):
                if existing_doc.get(key_field) == key_val:
                    store[existing_key] = doc_copy
                    return doc_copy
            store[key_val] = doc_copy
        return doc_copy

    async def get_one(self, collection: str, key_field: str, key_val: str) -> Optional[Dict[str, Any]]:
        if self.is_mongodb_connected:
            doc = await self._db[collection].find_one({key_field: key_val}, {"_id": 0})
            return doc
        store = self._memory.get(collection, {})
        direct = store.get(key_val)
        if direct is not None and direct.get(key_field) == key_val:
            return dict(direct)
        for doc in store.values():
            if doc.get(key_field) == key_val:
                return dict(doc)
        return None

    async def get_one_for_user(
        self,
        collection: str,
        key_field: str,
        key_val: str,
        user_id: str,
    ) -> Optional[Dict[str, Any]]:
        if not user_id or user_id == "default-user":
            return None
        if self.is_mongodb_connected:
            return await self._db[collection].find_one(
                {key_field: key_val, "user_id": user_id, "legacy_unowned": {"$ne": True}},
                {"_id": 0},
            )
        doc = self._memory.get(collection, {}).get(key_val)
        if doc and doc.get("user_id") == user_id and not doc.get("legacy_unowned"):
            return dict(doc)
        return None

    async def list_by_user(
        self,
        collection: str,
        user_id: str,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        if not user_id or user_id == "default-user":
            return []
        if self.is_mongodb_connected:
            cursor = (
                self._db[collection]
                .find({"user_id": user_id, "legacy_unowned": {"$ne": True}}, {"_id": 0})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return await cursor.to_list(length=limit)
        items = [
            dict(v)
            for v in self._memory.get(collection, {}).values()
            if v.get("user_id") == user_id and not v.get("legacy_unowned")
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

    async def delete_one_for_user(
        self,
        collection: str,
        key_field: str,
        key_val: str,
        user_id: str,
    ) -> bool:
        if not user_id or user_id == "default-user":
            return False
        if self.is_mongodb_connected:
            res = await self._db[collection].delete_one({key_field: key_val, "user_id": user_id})
            return res.deleted_count > 0
        store = self._memory.get(collection, {})
        doc = store.get(key_val)
        if doc and doc.get("user_id") == user_id:
            del store[key_val]
            return True
        return False

    async def delete_many_by_user(self, collection: str, user_id: str) -> int:
        if not user_id or user_id == "default-user":
            return 0
        if self.is_mongodb_connected:
            res = await self._db[collection].delete_many({"user_id": user_id})
            return int(res.deleted_count)
        store = self._memory.get(collection, {})
        keys = [k for k, v in store.items() if v.get("user_id") == user_id]
        for k in keys:
            del store[k]
        return len(keys)

    async def quarantine_legacy_records(self) -> Dict[str, int]:
        """Mark legacy unowned records (missing user_id or 'default-user') without deleting them."""
        counts: Dict[str, int] = {}
        for coll in ("conversations", "analyzed_images", "documents", "activity_history", "uploads"):
            if self.is_mongodb_connected:
                res = await self._db[coll].update_many(
                    {
                        "$or": [
                            {"user_id": {"$exists": False}},
                            {"user_id": None},
                            {"user_id": ""},
                            {"user_id": "default-user"},
                        ],
                        "legacy_unowned": {"$ne": True},
                    },
                    {"$set": {"legacy_unowned": True, "quarantined_at": utc_now_iso()}},
                )
                counts[coll] = int(res.modified_count)
            else:
                cnt = 0
                for doc in self._memory.get(coll, {}).values():
                    uid = doc.get("user_id")
                    if (not uid or uid == "default-user") and not doc.get("legacy_unowned"):
                        doc["legacy_unowned"] = True
                        doc["quarantined_at"] = utc_now_iso()
                        cnt += 1
                counts[coll] = cnt
        return counts

    async def record_activity(
        self,
        *,
        user_id: str,
        session_id: str,
        feature: str,
        title: str,
        input_summary: str = "",
        output_summary: str = "",
        conversation_id: Optional[str] = None,
        resource_id: Optional[str] = None,
        status: str = "success",
    ) -> Optional[Dict[str, Any]]:
        if not user_id or user_id == "default-user":
            return None
        import uuid
        now = utc_now_iso()
        record_id = str(uuid.uuid4())
        doc = {
            "record_id": record_id,
            "user_id": user_id,
            "session_id": session_id,
            "conversation_id": conversation_id,
            "resource_id": resource_id,
            "feature": feature,
            "title": (title or feature)[:120],
            "input_summary": (input_summary or "")[:300],
            "output_summary": (output_summary or "")[:500],
            "status": status,
            "created_at": now,
            "updated_at": now,
            "timestamp": now,
        }
        return await self.upsert("activity_history", "record_id", doc)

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
