from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_TTL_SEC = 7 * 24 * 3600  # 7 days
DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "data", "spatial_cache.sqlite")
)


class PersistentSpatialCache:
    """Thread-safe SQLite disk cache for global Nominatim geocodes and OSM layers."""

    def __init__(self, db_path: str = DB_PATH, ttl_sec: float = DEFAULT_TTL_SEC) -> None:
        self.db_path = db_path
        self.ttl_sec = ttl_sec
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS geocode_cache (
                    query_norm TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS osm_layer_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def get_geocode(self, query_norm: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, created_at FROM geocode_cache WHERE query_norm = ?",
                (query_norm,),
            ).fetchone()
            if not row:
                return None
            payload_json, created_at = row
            if now - created_at > self.ttl_sec:
                conn.execute("DELETE FROM geocode_cache WHERE query_norm = ?", (query_norm,))
                conn.commit()
                return None
            return json.loads(payload_json)

    def set_geocode(self, query_norm: str, payload: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO geocode_cache (query_norm, payload_json, created_at)
                VALUES (?, ?, ?)
                """,
                (query_norm, json.dumps(payload), time.time()),
            )
            conn.commit()

    def get_osm_layer(self, cache_key: str) -> Optional[Tuple[List[Dict[str, Any]], str]]:
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, source, created_at FROM osm_layer_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            payload_json, source, created_at = row
            if now - created_at > self.ttl_sec:
                conn.execute("DELETE FROM osm_layer_cache WHERE cache_key = ?", (cache_key,))
                conn.commit()
                return None
            return json.loads(payload_json), source

    def set_osm_layer(self, cache_key: str, features: List[Dict[str, Any]], source: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO osm_layer_cache (cache_key, payload_json, source, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (cache_key, json.dumps(features), source, time.time()),
            )
            conn.commit()


disk_cache = PersistentSpatialCache()
