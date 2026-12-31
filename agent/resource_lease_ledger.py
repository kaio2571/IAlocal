# SPDX-License-Identifier: GPL-2.0-only
"""Durable SQLite fencing leases; deliberately separate from resource telemetry."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import closing
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine_contracts import ContractError, ReservationState, ResourceLeaseGrant, ResourceProfile, ResourceReservation


class LeaseLedgerError(RuntimeError):
    """Base error for local lease ledger operations."""


class LeaseConflictError(LeaseLedgerError):
    """A non-expired lease already owns the requested resource scope."""


class LeaseAuthorizationError(LeaseLedgerError):
    """Caller is not authorized for the owner/consumer/resource tuple."""


class StaleLeaseError(LeaseLedgerError):
    """Grant no longer names the current durable fencing epoch."""


class SQLiteResourceLeaseLedger:
    """Multi-process lease ledger. Call run_guarded at every protected mutation."""

    def __init__(
        self, database_path: str | Path, *, authorize: Callable[..., bool],
        clock_ns: Callable[[], int] = time.time_ns,
    ) -> None:
        if not callable(authorize):
            raise TypeError("authorize callback is required")
        self.database_path = Path(database_path)
        self.authorize = authorize
        self.clock_ns = clock_ns
        self._prepare()

    def _prepare(self) -> None:
        parent = self.database_path.parent
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if parent.is_symlink() or not parent.is_dir() or self.database_path.is_symlink():
            raise LeaseLedgerError("lease_ledger_path_rejected")
        if self.database_path.exists():
            metadata = self.database_path.stat()
            if not self.database_path.is_file() or metadata.st_mode & 0o077:
                raise LeaseLedgerError("lease_ledger_permissions_invalid")
        try:
            with closing(self._connect()) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("PRAGMA synchronous=FULL")
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS resource_scopes(
                        resource_scope TEXT PRIMARY KEY,
                        epoch INTEGER NOT NULL CHECK(epoch >= 0),
                        current_reservation_id TEXT
                    );
                    CREATE TABLE IF NOT EXISTS resource_leases(
                        reservation_id TEXT PRIMARY KEY,
                        resource_scope TEXT NOT NULL,
                        owner_id TEXT NOT NULL,
                        consumer_id TEXT NOT NULL,
                        lease_epoch INTEGER NOT NULL CHECK(lease_epoch > 0),
                        profile_json TEXT NOT NULL,
                        state TEXT NOT NULL,
                        issued_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        expires_at_ns INTEGER NOT NULL,
                        FOREIGN KEY(resource_scope) REFERENCES resource_scopes(resource_scope)
                    );
                    CREATE INDEX IF NOT EXISTS resource_leases_scope_epoch
                        ON resource_leases(resource_scope, lease_epoch);
                    """
                )
            os.chmod(self.database_path, 0o600)
            os.chmod(parent, 0o700)
        except (OSError, sqlite3.Error) as exc:
            raise LeaseLedgerError("lease_ledger_initialize_failed") from exc

    def _connect(self) -> sqlite3.Connection:
        if self.database_path.is_symlink():
            raise LeaseLedgerError("lease_ledger_path_rejected")
        connection = sqlite3.connect(str(self.database_path), timeout=10.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    @staticmethod
    def _timestamp(value_ns: int) -> str:
        value = datetime.fromtimestamp(value_ns / 1_000_000_000, timezone.utc)
        return value.isoformat(timespec="microseconds").replace("+00:00", "Z")

    @staticmethod
    def _identifier(value: str, field: str) -> None:
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value):
            raise LeaseLedgerError("lease_" + field + "_invalid")

    @staticmethod
    def _ttl(ttl_seconds: int) -> None:
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 86_400:
            raise LeaseLedgerError("lease_ttl_out_of_range")

    def _authorize(self, owner_id: str, consumer_id: str, scope: str) -> None:
        try:
            permitted = self.authorize(owner_id=owner_id, consumer_id=consumer_id, resource_scope=scope)
        except Exception as exc:
            raise LeaseAuthorizationError("lease_authorization_failed") from exc
        if permitted is not True:
            raise LeaseAuthorizationError("lease_consumer_not_authorized")

    @staticmethod
    def _reservation(row: sqlite3.Row) -> ResourceReservation:
        try:
            return ResourceReservation(
                reservation_id=row["reservation_id"], owner_id=row["owner_id"],
                resource_scope=row["resource_scope"], consumer_id=row["consumer_id"],
                profile=ResourceProfile.from_dict(json.loads(row["profile_json"])),
                state=row["state"], issued_at=row["issued_at"], expires_at=row["expires_at"],
                hard=True, lease_epoch=int(row["lease_epoch"]),
            )
        except (ContractError, ValueError, TypeError, KeyError) as exc:
            raise LeaseLedgerError("lease_ledger_record_invalid") from exc

    def reserve(
        self, profile: ResourceProfile, *, resource_scope: str, owner_id: str,
        consumer_id: str, ttl_seconds: int,
    ) -> ResourceLeaseGrant:
        if not isinstance(profile, ResourceProfile):
            raise LeaseLedgerError("lease_profile_invalid")
        self._identifier(resource_scope, "resource_scope")
        self._identifier(owner_id, "owner_id")
        self._identifier(consumer_id, "consumer_id")
        self._ttl(ttl_seconds)
        self._authorize(owner_id, consumer_id, resource_scope)
        reservation_id = uuid.uuid4().hex
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                # Lock acquisition can block; TTL and expiry checks start here.
                now_ns = self.clock_ns()
                expiry_ns = now_ns + ttl_seconds * 1_000_000_000
                issued_at, expires_at = self._timestamp(now_ns), self._timestamp(expiry_ns)
                scope = connection.execute(
                    "SELECT epoch,current_reservation_id FROM resource_scopes WHERE resource_scope=?",
                    (resource_scope,),
                ).fetchone()
                if scope is None:
                    connection.execute(
                        "INSERT INTO resource_scopes(resource_scope,epoch,current_reservation_id) VALUES (?,0,NULL)",
                        (resource_scope,),
                    )
                    current_epoch, current_id = 0, None
                else:
                    current_epoch, current_id = int(scope["epoch"]), scope["current_reservation_id"]
                if current_id:
                    current = connection.execute(
                        "SELECT state,expires_at_ns FROM resource_leases WHERE reservation_id=?",
                        (current_id,),
                    ).fetchone()
                    if current and current["state"] == ReservationState.ACTIVE.value:
                        if int(current["expires_at_ns"]) > now_ns:
                            raise LeaseConflictError("resource_scope_already_leased")
                        connection.execute(
                            "UPDATE resource_leases SET state=? WHERE reservation_id=?",
                            (ReservationState.EXPIRED.value, current_id),
                        )
                epoch = current_epoch + 1
                connection.execute(
                    "UPDATE resource_scopes SET epoch=?,current_reservation_id=? WHERE resource_scope=?",
                    (epoch, reservation_id, resource_scope),
                )
                connection.execute(
                    """INSERT INTO resource_leases(
                       reservation_id,resource_scope,owner_id,consumer_id,lease_epoch,profile_json,
                       state,issued_at,expires_at,expires_at_ns) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (reservation_id,resource_scope,owner_id,consumer_id,epoch,profile.to_json(),
                     ReservationState.ACTIVE.value,issued_at,expires_at,expiry_ns),
                )
                row = connection.execute("SELECT * FROM resource_leases WHERE reservation_id=?",(reservation_id,)).fetchone()
                connection.commit()
        except LeaseLedgerError:
            raise
        except sqlite3.Error as exc:
            raise LeaseLedgerError("lease_ledger_reserve_failed") from exc
        return ResourceLeaseGrant(self._reservation(row))

    def _current_row(
        self, connection: sqlite3.Connection, grant: ResourceLeaseGrant,
        consumer_id: str,
    ) -> sqlite3.Row:
        if not isinstance(grant, ResourceLeaseGrant):
            raise StaleLeaseError("lease_grant_invalid")
        reservation = grant.reservation
        if consumer_id != reservation.consumer_id:
            raise LeaseAuthorizationError("lease_consumer_mismatch")
        self._authorize(reservation.owner_id, consumer_id, reservation.resource_scope)
        row = connection.execute("SELECT * FROM resource_leases WHERE reservation_id=?",
                                 (reservation.reservation_id,)).fetchone()
        scope = connection.execute("SELECT epoch,current_reservation_id FROM resource_scopes WHERE resource_scope=?",
                                   (reservation.resource_scope,)).fetchone()
        # Read the clock after the write lock and authorization, never before waiting.
        now_ns = self.clock_ns()
        if (row is None or scope is None or row["state"] != ReservationState.ACTIVE.value
            or int(row["lease_epoch"]) != reservation.lease_epoch
            or int(scope["epoch"]) != reservation.lease_epoch
            or scope["current_reservation_id"] != reservation.reservation_id
            or int(row["expires_at_ns"]) <= now_ns
            or row["owner_id"] != reservation.owner_id or row["consumer_id"] != consumer_id):
            raise StaleLeaseError("lease_epoch_is_stale_or_expired")
        return row

    def renew(self, grant: ResourceLeaseGrant, *, consumer_id: str, ttl_seconds: int) -> ResourceLeaseGrant:
        self._ttl(ttl_seconds)
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                row = self._current_row(connection, grant, consumer_id)
                expiry_ns = self.clock_ns() + ttl_seconds * 1_000_000_000
                connection.execute("UPDATE resource_leases SET expires_at=?,expires_at_ns=? WHERE reservation_id=?",
                                   (self._timestamp(expiry_ns), expiry_ns, row["reservation_id"]))
                updated = connection.execute("SELECT * FROM resource_leases WHERE reservation_id=?",
                                              (row["reservation_id"],)).fetchone()
                connection.commit()
        except LeaseLedgerError:
            raise
        except sqlite3.Error as exc:
            raise LeaseLedgerError("lease_ledger_renew_failed") from exc
        return ResourceLeaseGrant(self._reservation(updated))

    def get_reservation(self, reservation_id: str) -> ResourceReservation | None:
        if not isinstance(reservation_id, str) or not reservation_id:
            raise LeaseLedgerError("lease_reservation_id_invalid")
        try:
            with closing(self._connect()) as connection:
                row = connection.execute("SELECT * FROM resource_leases WHERE reservation_id=?",
                                         (reservation_id,)).fetchone()
        except sqlite3.Error as exc:
            raise LeaseLedgerError("lease_ledger_read_failed") from exc
        return self._reservation(row) if row is not None else None

    def release(self, grant: ResourceLeaseGrant, *, consumer_id: str) -> ResourceReservation:
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                row = self._current_row(connection, grant, consumer_id)
                connection.execute("UPDATE resource_leases SET state=? WHERE reservation_id=?",
                                   (ReservationState.RELEASED.value,row["reservation_id"]))
                connection.execute(
                    "UPDATE resource_scopes SET current_reservation_id=NULL WHERE resource_scope=? AND current_reservation_id=?",
                    (row["resource_scope"],row["reservation_id"]),
                )
                updated=connection.execute("SELECT * FROM resource_leases WHERE reservation_id=?",
                                           (row["reservation_id"],)).fetchone()
                connection.commit()
        except LeaseLedgerError:
            raise
        except sqlite3.Error as exc:
            raise LeaseLedgerError("lease_ledger_release_failed") from exc
        return self._reservation(updated)

    def run_guarded(self, grant: ResourceLeaseGrant, *, consumer_id: str, operation: Callable[[], Any]) -> Any:
        """Run a synchronous protected mutation while holding the ledger write lock."""
        if not callable(operation):
            raise LeaseLedgerError("lease_operation_not_callable")
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                self._current_row(connection, grant, consumer_id)
                result = operation()
                if hasattr(result, "__await__"):
                    close = getattr(result, "close", None)
                    if callable(close):
                        close()
                    raise LeaseLedgerError("lease_guarded_operation_must_be_synchronous")
                connection.commit()
                return result
        except LeaseLedgerError:
            raise
        except sqlite3.Error as exc:
            raise LeaseLedgerError("lease_guarded_operation_failed") from exc


__all__ = ["LeaseAuthorizationError","LeaseConflictError","LeaseLedgerError",
           "SQLiteResourceLeaseLedger","StaleLeaseError"]
