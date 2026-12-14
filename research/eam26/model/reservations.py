"""Isolated reservation bookkeeping using SQLite transaction serialization."""

from contextlib import closing, contextmanager
import sqlite3


SCHEMA = """
CREATE TABLE account (
    id TEXT PRIMARY KEY,
    total INTEGER NOT NULL CHECK (total > 0),
    used INTEGER NOT NULL CHECK (used >= 0),
    verified_until INTEGER NOT NULL,
    saved INTEGER NOT NULL DEFAULT 0 CHECK (saved >= 0)
);
CREATE TABLE destination (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES account(id),
    qualified_until INTEGER NOT NULL
);
CREATE TABLE reservation (
    request_id TEXT PRIMARY KEY,
    destination_id TEXT NOT NULL REFERENCES destination(id),
    planned INTEGER NOT NULL CHECK (planned > 0),
    expires INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('reserved','confirmed','cancelled','failed','expired')),
    actual INTEGER CHECK (actual >= 0)
);
"""


class ReservationBook:
    def __init__(self, path):
        self.path = path

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def initialize(self):
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    def reserve(self, request_id, destination_id, planned, expires, now, checked=False):
        if type(planned) is not int or planned <= 0 or expires <= now:
            return "INVALID_RESERVATION"
        with self.transaction() as db:
            self.expire(db, now)
            duplicate = db.execute(
                "SELECT 1 FROM reservation WHERE request_id=?", (request_id,)
            ).fetchone()
            if duplicate:
                return "DUPLICATE_REQUEST"
            storage = self.storage(db, destination_id)
            if storage is None:
                return "CAPACITY_UNKNOWN"
            account_id, total, used, saved, verified_until, qualified_until = storage
            if qualified_until <= now:
                return "DESTINATION_QUALIFICATION_EXPIRED"
            if verified_until <= now:
                return "CAPACITY_STALE"
            reserved = db.execute(
                """SELECT coalesce(sum(r.planned), 0)
                   FROM reservation r JOIN destination d ON r.destination_id=d.id
                   WHERE r.state='reserved' AND d.account_id=?""",
                (account_id,),
            ).fetchone()[0]
            projected = used + saved + reserved + planned
            if projected > total:
                return "INSUFFICIENT_SPACE"
            if 10 * projected >= 9 * total and not checked:
                return "INDIVIDUAL_CHECK_REQUIRED"
            db.execute(
                "INSERT INTO reservation VALUES (?, ?, ?, ?, 'reserved', NULL)",
                (request_id, destination_id, planned, expires),
            )
            if 5 * projected >= 4 * total:
                return "RESERVED_WITH_WARNING"
            return "RESERVED"

    def finalize(self, request_id, now, *, actual=None, disposition="confirmed", checked=False):
        if disposition not in {"confirmed", "cancelled", "failed"}:
            raise ValueError("Unsupported disposition")
        with self.transaction() as db:
            self.expire(db, now)
            reservation = db.execute(
                "SELECT destination_id, planned, state FROM reservation WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if reservation is None:
                return "REQUEST_UNKNOWN"
            destination, planned, state = reservation
            if state != "reserved":
                return state.upper()
            if disposition == "confirmed":
                storage = self.storage(db, destination)
                account_id, total, used, saved, verified_until, qualified_until = storage
                if qualified_until <= now:
                    return "DESTINATION_QUALIFICATION_EXPIRED"
                if verified_until <= now:
                    return "CAPACITY_STALE"
                if type(actual) is not int or actual < 0 or actual > planned:
                    return "ACTUAL_EXCEEDS_RESERVATION"
                reserved = db.execute(
                    """SELECT coalesce(sum(r.planned), 0)
                       FROM reservation r JOIN destination d ON r.destination_id=d.id
                       WHERE r.state='reserved' AND d.account_id=?""",
                    (account_id,),
                ).fetchone()[0]
                projected = used + saved + reserved - planned + actual
                if projected > total:
                    return "INSUFFICIENT_SPACE"
                if 10 * projected >= 9 * total and not checked:
                    return "INDIVIDUAL_CHECK_REQUIRED"
                db.execute("UPDATE account SET saved=saved+? WHERE id=?", (actual, account_id))
            else:
                actual = None
            db.execute(
                "UPDATE reservation SET state=?, actual=? WHERE request_id=?",
                (disposition, actual, request_id),
            )
            return disposition.upper()

    @staticmethod
    def expire(db, now):
        db.execute("UPDATE reservation SET state='expired' WHERE state='reserved' AND expires<=?", (now,))

    @staticmethod
    def storage(db, destination_id):
        return db.execute(
            """SELECT a.id, a.total, a.used, a.saved, a.verified_until, d.qualified_until
               FROM destination d JOIN account a ON d.account_id=a.id WHERE d.id=?""",
            (destination_id,),
        ).fetchone()
