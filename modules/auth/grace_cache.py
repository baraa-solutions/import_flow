"""
Single-Process Encrypted Refresh-Token Grace Cache (Design A)
=============================================================

Architecture & Single-Worker Assumption
---------------------------------------
This cache preserves strictly ONE active refresh-token row (`R2`) per `family_id`
during concurrent refresh races or transient response-drop retries within
`REFRESH_REUSE_GRACE_SECONDS` (10s, max `MAX_GRACE_HITS = 3`), without creating
parallel token chains (`R3`, `R4`, ...) and without revoking `R2` under legitimate tabs.

CRITICAL RUNTIME ASSUMPTION:
Because encrypted grace entries live exclusively in process RAM (never persisted to
SQLite or disk logs), all requests MUST be served by a SINGLE backend worker process
(`workers = 1`), matching ImportFlow's production launcher (`backend_runner.py`
with the Windows single-instance mutex `Local\\SorourLogisticsBackend`).
Running multiple workers (`WEB_CONCURRENCY > 1`, `UVICORN_WORKERS > 1`, or
`--workers > 1`) would desynchronize in-memory grace state across processes and cause
cross-worker false reuse rejections; `assert_single_worker_mode()` detects and blocks
multi-worker configuration explicitly.

Cryptography
------------
Uses `cryptography` (AES-256-GCM + RFC 5869 HKDF-SHA256) with no custom primitives:
- AES-256 key is derived per entry via `HKDF(SHA256)` using the presented raw
  parent refresh token (`R1`) as IKM and `settings.SECRET_KEY` as salt, bound via
  domain-separated `info` (`importflow-refresh-grace-v1:<family_id>`).
- Plaintext `(access_token, refresh_token)` is wiped from memory structs immediately
  after encryption; an attacker dumping server RAM cannot decrypt `R2` without
  already possessing `R1`.
- Associated Data (AAD) binds the ciphertext to `(user_id, family_id, r1_hash, r2_hash)`.
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import json
import os
import sys
import threading
import time
from typing import Dict, Mapping, Optional, Sequence, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import settings

MAX_GRACE_HITS = 3
MAX_GRACE_CACHE_ENTRIES = 2048


def normalize_client_ip(client_ip: Optional[str]) -> str:
    """Canonicalize client IP strings for consistent comparison (None -> '')."""
    if not client_ip:
        return ""
    raw = str(client_ip).strip()
    if not raw:
        return ""
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return raw.lower()


def _parse_positive_int(raw: Optional[str]) -> Optional[int]:
    if raw is None:
        return None
    val = raw.strip()
    if not val:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def detect_multi_worker_reason(
    environ: Optional[Mapping[str, str]] = None,
    argv: Optional[Sequence[str]] = None,
) -> Optional[str]:
    """
    Detect multi-worker ASGI/Uvicorn configuration that violates the single-process
    assumption of the in-memory grace cache. Returns a reason string or None.
    """
    env = os.environ if environ is None else environ
    args = list(sys.argv if argv is None else argv)

    for env_key in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        parsed = _parse_positive_int(env.get(env_key))
        if parsed is not None and parsed > 1:
            return f"Environment variable {env_key}={parsed} exceeds supported single-worker limit (1)."

    is_asgi_runner = bool(args) and any(
        runner in os.path.basename(args[0]).lower() for runner in ("uvicorn", "gunicorn")
    )
    for idx, token in enumerate(args):
        if token.startswith("--workers="):
            parsed = _parse_positive_int(token.split("=", 1)[1])
            if parsed is not None and parsed > 1:
                return f"CLI flag --workers={parsed} exceeds supported single-worker limit (1)."
        elif token == "--workers" and idx + 1 < len(args):
            parsed = _parse_positive_int(args[idx + 1])
            if parsed is not None and parsed > 1:
                return f"CLI flag --workers {parsed} exceeds supported single-worker limit (1)."
        elif is_asgi_runner and token == "-w" and idx + 1 < len(args):
            parsed = _parse_positive_int(args[idx + 1])
            if parsed is not None and parsed > 1:
                return f"CLI flag -w {parsed} exceeds supported single-worker limit (1)."
        elif is_asgi_runner and token.startswith("-w") and len(token) > 2:
            parsed = _parse_positive_int(token[2:])
            if parsed is not None and parsed > 1:
                return f"CLI flag {token} exceeds supported single-worker limit (1)."

    return None


def assert_single_worker_mode(
    environ: Optional[Mapping[str, str]] = None,
    argv: Optional[Sequence[str]] = None,
) -> None:
    """Fail loudly if the server is configured with more than one worker process."""
    reason = detect_multi_worker_reason(environ=environ, argv=argv)
    if reason:
        raise RuntimeError(
            "Single-worker mode is required for encrypted in-memory refresh grace cache: "
            + reason
        )


def _derive_grace_key(raw_parent_refresh: str, family_id: str) -> bytes:
    salt = settings.SECRET_KEY.encode("utf-8")
    info = f"importflow-refresh-grace-v1:{family_id}".encode("utf-8")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=info,
    ).derive(raw_parent_refresh.encode("utf-8"))


def _build_aad(user_id: int, family_id: str, parent_hash: str, child_hash: str) -> bytes:
    return f"{user_id}:{family_id}:{parent_hash}:{child_hash}".encode("utf-8")


@dataclass
class _EncryptedGraceEntry:
    parent_hash: str
    child_hash: str
    family_id: str
    user_id: int
    client_ip: str
    nonce: bytes
    ciphertext: bytes
    access_exp_ts: int
    original_expires_in: int
    grace_expires_mono: float
    hits: int = 0


class EncryptedRefreshGraceCache:
    """Thread-safe, bounded, single-process AEAD cache for refresh grace replays."""

    def __init__(self, max_hits: int = MAX_GRACE_HITS, max_entries: int = MAX_GRACE_CACHE_ENTRIES):
        self.max_hits = max_hits
        self.max_entries = max_entries
        self._rotate_serializer = threading.Lock()
        self._entries_lock = threading.RLock()
        self._entries: Dict[str, _EncryptedGraceEntry] = {}
        self._user_generations: Dict[int, int] = {}
        self._invalidation_epoch: int = 0
        self._user_last_invalidation_epoch: Dict[int, int] = {}

    @property
    def rotate_lock(self) -> threading.Lock:
        """Serializes SQLite refresh commit + grace cache write inside one worker."""
        return self._rotate_serializer

    def _prune_expired_locked(self, now_mono: Optional[float] = None) -> int:
        now_m = time.monotonic() if now_mono is None else now_mono
        expired_keys = [
            key for key, entry in self._entries.items() if now_m > entry.grace_expires_mono
        ]
        for key in expired_keys:
            self._entries.pop(key, None)
        return len(expired_keys)

    def _invalidate_family_locked(self, family_id: str) -> int:
        to_delete = [k for k, v in self._entries.items() if v.family_id == family_id]
        for k in to_delete:
            self._entries.pop(k, None)
        return len(to_delete)

    def _invalidate_user_locked(self, user_id: int) -> int:
        to_delete = [k for k, v in self._entries.items() if v.user_id == user_id]
        for k in to_delete:
            self._entries.pop(k, None)
        return len(to_delete)

    def prune_expired(self, now_mono: Optional[float] = None) -> int:
        with self._entries_lock:
            return self._prune_expired_locked(now_mono=now_mono)

    def _build_entry(
        self,
        *,
        raw_parent_refresh: str,
        parent_hash: str,
        child_hash: str,
        family_id: str,
        user_id: int,
        client_ip: Optional[str],
        access_token: str,
        new_refresh_token: str,
        access_exp_ts: int,
        original_expires_in: int,
        grace_seconds: float,
    ) -> _EncryptedGraceEntry:
        assert_single_worker_mode()
        key = _derive_grace_key(raw_parent_refresh, family_id)
        nonce = os.urandom(12)
        aad = _build_aad(user_id, family_id, parent_hash, child_hash)
        payload = json.dumps(
            {
                "access_token": access_token,
                "refresh_token": new_refresh_token,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        ciphertext = AESGCM(key).encrypt(nonce, payload, aad)

        return _EncryptedGraceEntry(
            parent_hash=parent_hash,
            child_hash=child_hash,
            family_id=family_id,
            user_id=user_id,
            client_ip=normalize_client_ip(client_ip),
            nonce=nonce,
            ciphertext=ciphertext,
            access_exp_ts=access_exp_ts,
            original_expires_in=original_expires_in,
            grace_expires_mono=time.monotonic() + max(0.0, float(grace_seconds)),
            hits=0,
        )

    def _store_entry_locked(self, parent_hash: str, entry: _EncryptedGraceEntry) -> None:
        self._prune_expired_locked()
        # Keep strictly at most one active grace entry per family.
        self._invalidate_family_locked(entry.family_id)
        while len(self._entries) >= self.max_entries:
            oldest_key = next(iter(self._entries))
            self._entries.pop(oldest_key, None)
        self._entries[parent_hash] = entry

    def get_user_generation(self, user_id: Optional[int]) -> int:
        """Return the monotonic per-user invalidation generation counter."""
        if user_id is None:
            return 0
        with self._entries_lock:
            return self._user_generations.get(user_id, 0)

    def capture_invalidation_epoch(self) -> int:
        """Capture the monotonic invalidation epoch before reading DB in rotate_refresh_token."""
        with self._entries_lock:
            return self._invalidation_epoch

    def store(
        self,
        *,
        raw_parent_refresh: str,
        parent_hash: str,
        child_hash: str,
        family_id: str,
        user_id: int,
        client_ip: Optional[str],
        access_token: str,
        new_refresh_token: str,
        access_exp_ts: int,
        original_expires_in: int,
        grace_seconds: float,
    ) -> None:
        entry = self._build_entry(
            raw_parent_refresh=raw_parent_refresh,
            parent_hash=parent_hash,
            child_hash=child_hash,
            family_id=family_id,
            user_id=user_id,
            client_ip=client_ip,
            access_token=access_token,
            new_refresh_token=new_refresh_token,
            access_exp_ts=access_exp_ts,
            original_expires_in=original_expires_in,
            grace_seconds=grace_seconds,
        )
        with self._entries_lock:
            self._store_entry_locked(parent_hash, entry)

    def store_if_epoch_current(
        self,
        *,
        captured_epoch: int,
        raw_parent_refresh: str,
        parent_hash: str,
        child_hash: str,
        family_id: str,
        user_id: int,
        client_ip: Optional[str],
        access_token: str,
        new_refresh_token: str,
        access_exp_ts: int,
        original_expires_in: int,
        grace_seconds: float,
    ) -> bool:
        """
        Store an encrypted grace entry only if `user_id` was not invalidated via
        `invalidate_user()` after `captured_epoch`.
        """
        entry = self._build_entry(
            raw_parent_refresh=raw_parent_refresh,
            parent_hash=parent_hash,
            child_hash=child_hash,
            family_id=family_id,
            user_id=user_id,
            client_ip=client_ip,
            access_token=access_token,
            new_refresh_token=new_refresh_token,
            access_exp_ts=access_exp_ts,
            original_expires_in=original_expires_in,
            grace_seconds=grace_seconds,
        )
        with self._entries_lock:
            if self._user_last_invalidation_epoch.get(user_id, 0) > captured_epoch:
                return False
            self._store_entry_locked(parent_hash, entry)
            return True

    def consume(
        self,
        *,
        raw_parent_refresh: str,
        parent_hash: str,
        expected_child_hash: str,
        expected_family_id: str,
        expected_user_id: int,
        client_ip: Optional[str],
        now_unix_ts: Optional[int] = None,
    ) -> Tuple[Optional[Tuple[str, str, int]], str]:
        """
        Attempt to satisfy a grace replay without issuing a new refresh token.

        Returns `(result_tuple, reason)`:
        - On success: `((access_token, refresh_token, remaining_expires_in), "ok")`
        - On rejection: `(None, reason)` and immediately purges the family entry.
        """
        assert_single_worker_mode()
        now_mono = time.monotonic()
        with self._entries_lock:
            self._prune_expired_locked(now_mono)
            entry = self._entries.get(parent_hash)
            if entry is None:
                return None, "missing_grace_entry"

            if now_mono > entry.grace_expires_mono:
                self._invalidate_family_locked(entry.family_id)
                return None, "grace_expired"

            if (
                entry.child_hash != expected_child_hash
                or entry.family_id != expected_family_id
                or entry.user_id != expected_user_id
            ):
                self._invalidate_family_locked(expected_family_id)
                return None, "lineage_mismatch"

            if normalize_client_ip(client_ip) != entry.client_ip:
                self._invalidate_family_locked(entry.family_id)
                return None, "client_ip_mismatch"

            if entry.hits >= self.max_hits:
                self._invalidate_family_locked(entry.family_id)
                return None, "max_grace_hits_exceeded"

            key = _derive_grace_key(raw_parent_refresh, entry.family_id)
            aad = _build_aad(entry.user_id, entry.family_id, entry.parent_hash, entry.child_hash)
            try:
                plaintext = AESGCM(key).decrypt(entry.nonce, entry.ciphertext, aad)
                decoded = json.loads(plaintext.decode("utf-8"))
            except (InvalidTag, ValueError, UnicodeDecodeError):
                self._invalidate_family_locked(entry.family_id)
                return None, "decrypt_failed"

            entry.hits += 1
            now_int = int(time.time()) if now_unix_ts is None else int(now_unix_ts)
            remaining = max(0, min(entry.original_expires_in, entry.access_exp_ts - now_int))
            return (decoded["access_token"], decoded["refresh_token"], remaining), "ok"

    def invalidate_family(self, family_id: Optional[str]) -> int:
        if not family_id:
            return 0
        with self._entries_lock:
            self._prune_expired_locked()
            return self._invalidate_family_locked(family_id)

    def invalidate_user(self, user_id: Optional[int]) -> int:
        if user_id is None:
            return 0
        with self._entries_lock:
            self._prune_expired_locked()
            self._user_generations[user_id] = self._user_generations.get(user_id, 0) + 1
            self._invalidation_epoch += 1
            self._user_last_invalidation_epoch[user_id] = self._invalidation_epoch
            return self._invalidate_user_locked(user_id)

    def clear(self) -> None:
        with self._entries_lock:
            self._entries.clear()
            self._user_generations.clear()
            self._invalidation_epoch = 0
            self._user_last_invalidation_epoch.clear()

    def count_entries(self, family_id: Optional[str] = None, user_id: Optional[int] = None) -> int:
        """Inspect active (unexpired) entry count safely (for tests and diagnostics)."""
        with self._entries_lock:
            self._prune_expired_locked()
            return sum(
                1
                for e in self._entries.values()
                if (family_id is None or e.family_id == family_id)
                and (user_id is None or e.user_id == user_id)
            )


refresh_grace_cache = EncryptedRefreshGraceCache(max_hits=MAX_GRACE_HITS)
