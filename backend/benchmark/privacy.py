"""Synthetic-only JSON fixture storage for isolated benchmark experiments.

This module is intentionally independent of production persistence. It stores
local JSON files only: files are unencrypted and suitable only for synthetic
material. No access-control, backup-expiry, or infrastructure guarantees are
provided. Retention settings below are unapproved proposals, not policy.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_AUDIT_FILE = "deletion_audit.jsonl"
_FIXTURE_DIRECTORY = "fixtures"
_MAX_FIXTURE_BYTES = 1_000_000
_FORBIDDEN_KEYS = frozenset(
    {
        "address",
        "audio",
        "audiobytes",
        "audiopath",
        "audiouri",
        "blob",
        "contact",
        "email",
        "filepath",
        "media",
        "mediauri",
        "name",
        "participant",
        "participantid",
        "phone",
        "payload",
        "recording",
        "rawresponse",
        "requestbody",
        "response",
        "responsebody",
        "subjectid",
        "userid",
        "waveform",
    }
)


class PrivacyStoreError(Exception):
    """Base exception for invalid benchmark-storage operations."""


class InvalidIdentifierError(PrivacyStoreError, ValueError):
    """Raised when an identifier is not a safe single path component."""


class UnsafeRootError(PrivacyStoreError, ValueError):
    """Raised when a storage root is missing, relative, or protected."""


class InvalidFixtureError(PrivacyStoreError, ValueError):
    """Raised when fixture data is not permitted synthetic JSON."""


class FixtureNotFoundError(PrivacyStoreError, FileNotFoundError):
    """Raised when a requested fixture does not exist."""


class CorruptFixtureError(PrivacyStoreError):
    """Raised when a stored fixture is not a valid record."""


@dataclass(frozen=True)
class RetentionPolicy:
    """Configurable proposed values; they are unapproved and not guarantees.

    ``proposed_backup_expiry_days`` is informational only. This module does
    not create, discover, or expire backups.
    """

    fixture_retention_days: int = 90
    withdrawal_deletion_days: int = 7
    proposed_backup_expiry_days: int = 30

    def __post_init__(self) -> None:
        for field_name in (
            "fixture_retention_days",
            "withdrawal_deletion_days",
            "proposed_backup_expiry_days",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{field_name} must be a positive integer")
        if self.fixture_retention_days > 90:
            raise ValueError("fixture_retention_days must not exceed the proposed 90-day maximum")
        if self.withdrawal_deletion_days > 7:
            raise ValueError("withdrawal_deletion_days must not exceed the proposed 7-day target")
        if self.proposed_backup_expiry_days > 30:
            raise ValueError("proposed_backup_expiry_days must not exceed the proposed 30-day target")


@dataclass(frozen=True)
class FixtureMetadata:
    fixture_id: str
    created_at: str
    expires_at: str
    retention_days: int
    proposed_withdrawal_deletion_days: int
    proposed_backup_expiry_days: int
    policy_status: str = "proposed_unapproved"


@dataclass(frozen=True)
class FixtureRecord:
    metadata: FixtureMetadata
    fixture: dict[str, Any]


@dataclass(frozen=True)
class DeletionResult:
    deleted: bool
    operation: str
    deleted_at: str | None


@dataclass(frozen=True)
class ExpiryResult:
    deleted_count: int
    evaluated_at: str


def _utc_datetime(value: datetime | None, *, parameter: str) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        raise TypeError(f"{parameter} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{parameter} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _identifier(value: str) -> str:
    if not isinstance(value, str) or _IDENTIFIER_RE.fullmatch(value) is None:
        raise InvalidIdentifierError(
            "identifier must match [A-Za-z0-9][A-Za-z0-9_-]{0,63}"
        )
    return value


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _validate_root(root: str | os.PathLike[str]) -> Path:
    if isinstance(root, (str, os.PathLike)):
        raw_root = os.fspath(root)
    else:
        raise UnsafeRootError("root must be an explicitly supplied path")
    if not raw_root:
        raise UnsafeRootError("root must not be empty")
    candidate = Path(raw_root).expanduser()
    if not candidate.is_absolute():
        raise UnsafeRootError("root must be an absolute path")
    resolved = candidate.resolve()

    backend_dir = Path(__file__).resolve().parents[1]
    project_dir = backend_dir.parent.resolve()
    if _is_within(resolved, project_dir):
        raise UnsafeRootError("root overlaps a protected production location")
    if resolved.exists() and not resolved.is_dir():
        raise UnsafeRootError("root exists and is not a directory")
    return resolved


def _check_fixture(value: Any, path: str = "fixture") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not (float("-inf") < value < float("inf")):
            raise InvalidFixtureError(f"{path} contains a non-finite number")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _check_fixture(item, f"{path}[{index}]")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise InvalidFixtureError(f"{path} contains a non-string key")
            normalized = re.sub(r"[^a-z0-9]", "", key.lower())
            if normalized in _FORBIDDEN_KEYS or any(
                marker in normalized
                for marker in (
                    "address",
                    "audiobytes",
                    "audiodata",
                    "audiofile",
                    "audiopath",
                    "audiouri",
                    "contact",
                    "email",
                    "filepath",
                    "media",
                    "participant",
                    "personal",
                    "phone",
                    "recording",
                    "speakername",
                    "subjectid",
                    "userid",
                    "waveform",
                )
            ) or (
                "audio" in normalized
                and normalized
                not in {
                    "audiodurationseconds",
                    "inputaudioseconds",
                    "outputaudioseconds",
                }
            ):
                raise InvalidFixtureError(
                    f"{path} contains a prohibited media or identity field"
                )
            _check_fixture(item, f"{path}.{key}")
        return
    raise InvalidFixtureError(f"{path} must contain JSON-compatible values only")


class PrivacyStore:
    """Store synthetic JSON fixtures beneath a caller-supplied absolute root."""

    def __init__(
        self,
        root: str | os.PathLike[str],
        policy: RetentionPolicy | None = None,
    ) -> None:
        self.root = _validate_root(root)
        self.policy = policy if policy is not None else RetentionPolicy()
        if not isinstance(self.policy, RetentionPolicy):
            raise TypeError("policy must be a RetentionPolicy")
        self.fixtures_path = self.root / _FIXTURE_DIRECTORY
        self.audit_path = self.root / _AUDIT_FILE
        self.fixtures_path.mkdir(parents=True, exist_ok=True)
        if self.fixtures_path.resolve() != self.fixtures_path:
            raise UnsafeRootError("fixture directory must not be a symbolic link")

    def store_fixture(
        self,
        fixture_id: str,
        fixture: Mapping[str, Any],
        *,
        expires_at: datetime | None = None,
    ) -> FixtureMetadata:
        """Create a fixture record; fixture data must declare ``synthetic: true``."""
        safe_id = _identifier(fixture_id)
        if not isinstance(fixture, Mapping) or fixture.get("synthetic") is not True:
            raise InvalidFixtureError("fixture must be a mapping with synthetic=true")
        _check_fixture(fixture)
        now = datetime.now(timezone.utc)
        expiry = (
            _utc_datetime(expires_at, parameter="expires_at")
            if expires_at is not None
            else now + timedelta(days=self.policy.fixture_retention_days)
        )
        if expiry <= now:
            raise ValueError("expires_at must be later than the current time")
        if expiry > now + timedelta(days=self.policy.fixture_retention_days):
            raise ValueError(
                "expires_at must not exceed the proposed fixture retention period"
            )
        metadata = FixtureMetadata(
            fixture_id=safe_id,
            created_at=_timestamp(now),
            expires_at=_timestamp(expiry),
            retention_days=self.policy.fixture_retention_days,
            proposed_withdrawal_deletion_days=self.policy.withdrawal_deletion_days,
            proposed_backup_expiry_days=self.policy.proposed_backup_expiry_days,
        )
        record = {
            "metadata": {
                "fixture_id": metadata.fixture_id,
                "created_at": metadata.created_at,
                "expires_at": metadata.expires_at,
                "retention_days": metadata.retention_days,
                "proposed_withdrawal_deletion_days": (
                    metadata.proposed_withdrawal_deletion_days
                ),
                "proposed_backup_expiry_days": metadata.proposed_backup_expiry_days,
                "policy_status": metadata.policy_status,
            },
            "fixture": dict(fixture),
        }
        try:
            serialized = json.dumps(
                record, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
        except (TypeError, ValueError) as exc:
            raise InvalidFixtureError("fixture must be JSON serializable") from exc
        path = self._fixture_path(safe_id)
        self._check_store_paths(path)
        if len(serialized.encode("utf-8")) > _MAX_FIXTURE_BYTES:
            raise InvalidFixtureError("fixture exceeds the 1 MB storage limit")
        if path.is_symlink():
            raise FileExistsError(f"fixture already exists: {safe_id}")
        try:
            with path.open("x", encoding="utf-8") as fixture_file:
                fixture_file.write(serialized)
        except FileExistsError:
            raise FileExistsError(f"fixture already exists: {safe_id}") from None
        return metadata

    def load_fixture(self, fixture_id: str) -> FixtureRecord:
        """Load a fixture or raise ``FixtureNotFoundError``/``CorruptFixtureError``."""
        path = self._fixture_path(_identifier(fixture_id))
        self._check_store_paths(path)
        if path.is_symlink():
            raise CorruptFixtureError("stored fixture record is invalid")
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise FixtureNotFoundError("fixture not found") from exc
        try:
            record = json.loads(raw)
            metadata = record["metadata"]
            fixture = record["fixture"]
            result_metadata = FixtureMetadata(
                fixture_id=metadata["fixture_id"],
                created_at=metadata["created_at"],
                expires_at=metadata["expires_at"],
                retention_days=metadata["retention_days"],
                proposed_withdrawal_deletion_days=metadata[
                    "proposed_withdrawal_deletion_days"
                ],
                proposed_backup_expiry_days=metadata["proposed_backup_expiry_days"],
                policy_status=metadata["policy_status"],
            )
            for timestamp in (result_metadata.created_at, result_metadata.expires_at):
                parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    raise ValueError("stored timestamps must be timezone-aware")
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise CorruptFixtureError("stored fixture record is invalid") from exc
        except ValueError as exc:
            raise CorruptFixtureError("stored fixture record is invalid") from exc
        if result_metadata.fixture_id != fixture_id or not isinstance(fixture, dict):
            raise CorruptFixtureError("stored fixture record is invalid")
        try:
            if fixture.get("synthetic") is not True:
                raise ValueError("fixture is not marked synthetic")
            _check_fixture(fixture)
        except (InvalidFixtureError, TypeError, ValueError) as exc:
            raise CorruptFixtureError("stored fixture record is invalid") from exc
        return FixtureRecord(result_metadata, fixture)

    def delete_fixture(self, fixture_id: str) -> DeletionResult:
        """Delete a fixture; audit records contain no fixture payload or ID."""
        return self._delete(fixture_id, operation="delete")

    def withdraw_fixture(self, fixture_id: str) -> DeletionResult:
        """Immediately delete a withdrawn fixture and record a content-free audit."""
        return self._delete(fixture_id, operation="withdrawal")

    def expire_fixtures(self, *, as_of: datetime | None = None) -> ExpiryResult:
        """Delete fixtures whose metadata expiry is at or before ``as_of``."""
        now = _utc_datetime(as_of, parameter="as_of")
        expired: list[Path] = []
        for path in self.fixtures_path.glob("*.json"):
            record = self.load_fixture(path.stem)
            expiry = datetime.fromisoformat(
                record.metadata.expires_at.replace("Z", "+00:00")
            )
            if expiry <= now:
                expired.append(path)
        for path in expired:
            path.unlink()
        if expired:
            self._append_audit("expiry", len(expired), now)
        return ExpiryResult(len(expired), _timestamp(now))

    def _fixture_path(self, fixture_id: str) -> Path:
        return self.fixtures_path / f"{fixture_id}.json"

    def _check_store_paths(self, fixture_path: Path) -> None:
        if self.fixtures_path.resolve() != self.fixtures_path:
            raise UnsafeRootError("fixture directory must not be a symbolic link")
        if fixture_path.parent != self.fixtures_path:
            raise UnsafeRootError("fixture path escaped the storage directory")

    def _delete(self, fixture_id: str, *, operation: str) -> DeletionResult:
        path = self._fixture_path(_identifier(fixture_id))
        self._check_store_paths(path)
        if path.is_symlink():
            raise CorruptFixtureError("stored fixture record is invalid")
        try:
            path.unlink()
        except FileNotFoundError:
            return DeletionResult(False, "not_found", None)
        deleted_at = datetime.now(timezone.utc)
        self._append_audit(operation, 1, deleted_at)
        return DeletionResult(True, operation, _timestamp(deleted_at))

    def _append_audit(self, operation: str, count: int, at: datetime) -> None:
        if self.audit_path.is_symlink() or (
            self.audit_path.exists() and not self.audit_path.is_file()
        ):
            raise UnsafeRootError("audit path must be a regular local file")
        entry = {
            "at": _timestamp(at),
            "operation": operation,
            "count": count,
        }
        with self.audit_path.open("a", encoding="utf-8") as audit:
            audit.write(json.dumps(entry, separators=(",", ":")) + "\n")


__all__ = [
    "CorruptFixtureError",
    "DeletionResult",
    "ExpiryResult",
    "FixtureMetadata",
    "FixtureNotFoundError",
    "FixtureRecord",
    "InvalidFixtureError",
    "InvalidIdentifierError",
    "PrivacyStore",
    "PrivacyStoreError",
    "RetentionPolicy",
    "UnsafeRootError",
]
