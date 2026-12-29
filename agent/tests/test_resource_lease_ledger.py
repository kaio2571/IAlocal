from __future__ import annotations

import multiprocessing
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine_contracts import ResourceLeaseCoordinator, ResourceProfile
from resource_lease_ledger import LeaseAuthorizationError, LeaseConflictError, SQLiteResourceLeaseLedger, StaleLeaseError


def _allow(**_kwargs):
    return True


def _race_worker(database: str, owner: str, barrier, queue) -> None:
    ledger = SQLiteResourceLeaseLedger(database, authorize=_allow)
    profile = ResourceProfile(
        profile_id="race-profile", ram_bytes=1024, pinned_ram_bytes=0, cpu_threads=1, disk_bytes=0,
        device_memory_bytes={}, confidence="medium", estimator_id="test_estimator", estimator_version="1",
    )
    barrier.wait(timeout=10)
    try:
        grant = ledger.reserve(profile, resource_scope="gpu-0", owner_id=owner,
                               consumer_id="runtime-worker", ttl_seconds=30)
        queue.put(("acquired", grant.reservation.lease_epoch))
    except LeaseConflictError:
        queue.put(("conflict", owner))


class SQLiteResourceLeaseLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp.name) / "leases.sqlite3")
        self.now = [1_800_000_000_000_000_000]
        self.ledger = SQLiteResourceLeaseLedger(
            self.database, authorize=_allow, clock_ns=lambda: self.now[0]
        )
        self.profile = ResourceProfile(
            profile_id="test-profile", ram_bytes=4096, pinned_ram_bytes=0, cpu_threads=2, disk_bytes=1024,
            device_memory_bytes={"gpu-0":2048}, confidence="medium", estimator_id="test_estimator",
            estimator_version="1",
        )

    def tearDown(self):
        self.temp.cleanup()

    def reserve(self, owner="worker-a", ttl=2):
        return self.ledger.reserve(self.profile, resource_scope="gpu-0", owner_id=owner,
                                   consumer_id="runtime-worker", ttl_seconds=ttl)

    def test_sqlite_ledger_implements_the_shared_lease_protocol(self):
        self.assertIsInstance(self.ledger, ResourceLeaseCoordinator)

    def test_monotonic_epoch_survives_restart_and_rejects_obsolete_worker(self):
        first = self.reserve()
        restarted = SQLiteResourceLeaseLedger(self.database, authorize=_allow, clock_ns=lambda:self.now[0])
        self.now[0] += 3_000_000_000
        second = restarted.reserve(self.profile, resource_scope="gpu-0", owner_id="worker-b",
                                   consumer_id="runtime-worker", ttl_seconds=2)
        self.assertGreater(second.reservation.lease_epoch, first.reservation.lease_epoch)
        with self.assertRaises(StaleLeaseError):
            restarted.run_guarded(first, consumer_id="runtime-worker", operation=lambda:"unsafe")
        self.assertEqual(restarted.run_guarded(second, consumer_id="runtime-worker", operation=lambda:"safe"),"safe")

    def test_renewal_preserves_epoch_and_release_invalidates_grant(self):
        first = self.reserve()
        renewed = self.ledger.renew(first, consumer_id="runtime-worker", ttl_seconds=5)
        self.assertEqual(renewed.reservation.lease_epoch, first.reservation.lease_epoch)
        released = self.ledger.release(renewed, consumer_id="runtime-worker")
        self.assertEqual(released.state.value, "released")
        with self.assertRaises(StaleLeaseError):
            self.ledger.run_guarded(renewed, consumer_id="runtime-worker", operation=lambda:None)

    def test_authorization_and_consumer_identity_are_enforced(self):
        denied = SQLiteResourceLeaseLedger(self.database, authorize=lambda **_kwargs:False,
                                           clock_ns=lambda:self.now[0])
        with self.assertRaises(LeaseAuthorizationError):
            denied.reserve(self.profile, resource_scope="gpu-0", owner_id="worker-a",
                           consumer_id="runtime-worker", ttl_seconds=2)
        grant = self.reserve()
        with self.assertRaises(LeaseAuthorizationError):
            self.ledger.run_guarded(grant, consumer_id="other-consumer", operation=lambda:None)

    def test_expired_lease_is_taken_over_with_higher_epoch(self):
        first=self.reserve(ttl=1)
        self.now[0]+=2_000_000_000
        second=self.reserve(owner="worker-b",ttl=2)
        self.assertGreater(second.reservation.lease_epoch,first.reservation.lease_epoch)
        self.assertEqual(self.ledger.get_reservation(first.reservation.reservation_id).state.value,"expired")

    def _advance_clock_on_write_lock(self, seconds):
        """Use real SQLite, advancing the test clock as BEGIN IMMEDIATE returns."""
        connect = self.ledger._connect
        now = self.now

        class DelayedConnection:
            def __init__(self):
                self.connection = connect()

            def execute(self, sql, *args):
                result = self.connection.execute(sql, *args)
                if sql == "BEGIN IMMEDIATE":
                    now[0] += seconds * 1_000_000_000
                return result

            def __getattr__(self, name):
                return getattr(self.connection, name)

        return patch.object(self.ledger, "_connect", side_effect=DelayedConnection)

    def test_reservation_ttl_starts_after_write_lock(self):
        with self._advance_clock_on_write_lock(3):
            grant = self.reserve(ttl=1)
        self.assertEqual(self.ledger.run_guarded(
            grant, consumer_id="runtime-worker", operation=lambda: "safe"), "safe")

    def test_expired_while_waiting_for_lock_cannot_mutate_renew_or_release(self):
        for action in ("guard", "renew", "release"):
            with self.subTest(action=action):
                self.now[0] += 10_000_000_000
                grant = self.reserve(ttl=1)
                calls = []
                with self._advance_clock_on_write_lock(2), self.assertRaises(StaleLeaseError):
                    if action == "guard":
                        self.ledger.run_guarded(grant, consumer_id="runtime-worker",
                                                operation=lambda: calls.append("unsafe"))
                    elif action == "renew":
                        self.ledger.renew(grant, consumer_id="runtime-worker", ttl_seconds=5)
                    else:
                        self.ledger.release(grant, consumer_id="runtime-worker")
                self.assertEqual(calls, [])

    def test_two_independent_processes_cannot_acquire_same_scope(self):
        context=multiprocessing.get_context("spawn")
        barrier=context.Barrier(2)
        queue=context.Queue()
        workers=[context.Process(target=_race_worker,args=(self.database,f"worker-{i}",barrier,queue))
                 for i in range(2)]
        for worker in workers: worker.start()
        results=[queue.get(timeout=20) for _ in workers]
        for worker in workers:
            worker.join(timeout=20)
            self.assertEqual(worker.exitcode,0)
        self.assertEqual(sorted(item[0] for item in results),["acquired","conflict"])


if __name__ == "__main__":
    unittest.main()
