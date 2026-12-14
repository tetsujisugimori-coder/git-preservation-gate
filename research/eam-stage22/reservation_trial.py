"""Synthetic reservation rollback guard for the Stage 20 SQLite trial.

The witness is a second local SQLite database used to exercise the protocol.
A separate directory is only a fault-injection boundary here.
"""

from contextlib import closing, contextmanager
from pathlib import Path
import secrets
import sqlite3

from integrated import Stopped, Trial, digest, require


class ReservationWitness:
    def __init__(self, directory):
        parent = Path(directory)
        require(parent.is_dir() and not parent.is_symlink(), "WITNESS_DIRECTORY_REQUIRED")
        self.path = parent.resolve() / "eam22-synthetic-reservation-witness.sqlite"

    @contextmanager
    def db(self, *, write=False):
        require(self.path.is_file() and not self.path.is_symlink(), "RESERVATION_WITNESS_UNAVAILABLE")
        uri = self.path.as_uri() + ("?mode=rw" if write else "?mode=ro")
        try:
            with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
                require(db.execute("PRAGMA application_id").fetchone()[0] == 1161907506,
                        "NOT_SYNTHETIC_RESERVATION_WITNESS")
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    yield db
                    db.execute("COMMIT")
                except BaseException:
                    if db.in_transaction:
                        db.execute("ROLLBACK")
                    raise
        except sqlite3.Error as err:
            raise Stopped("RESERVATION_WITNESS_UNAVAILABLE") from err

    def initialize(self, pin):
        require(not any(self.path.parent.iterdir()), "FRESH_WITNESS_DIRECTORY_REQUIRED")
        with self.path.open("xb"):
            pass
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                BEGIN IMMEDIATE;
                PRAGMA application_id=1161907506;
                CREATE TABLE history(
                    generation INTEGER PRIMARY KEY,
                    pin TEXT NOT NULL
                );
                CREATE TABLE pending(
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    token TEXT NOT NULL,
                    target_pin TEXT
                );
            """)
            db.execute("INSERT INTO history VALUES (1, ?)", (pin,))

    @staticmethod
    def _check(db, local_pin):
        require(db.execute("SELECT 1 FROM pending").fetchone() is None, "RESERVATION_RECOVERY_REQUIRED")
        current = db.execute("SELECT pin FROM history ORDER BY generation DESC LIMIT 1").fetchone()
        require(current is not None and current[0] == local_pin, "RESERVATION_ROLLBACK_OR_CONFLICT")

    def check(self, local_pin):
        with self.db() as db:
            self._check(db, local_pin)

    def claim(self, local_pin):
        with self.db(write=True) as db:
            self._check(db, local_pin)
            token = secrets.token_hex(16)
            db.execute("INSERT INTO pending VALUES (1, ?, NULL)", (token,))
        return token

    def cancel_unprepared(self, token):
        with self.db(write=True) as db:
            changed = db.execute("DELETE FROM pending WHERE token=? AND target_pin IS NULL", (token,))
            require(changed.rowcount == 1, "RESERVATION_RECOVERY_REQUIRED")

    def prepare(self, token, target_pin):
        with self.db(write=True) as db:
            changed = db.execute("UPDATE pending SET target_pin=? WHERE token=? AND target_pin IS NULL",
                                 (target_pin, token))
            require(changed.rowcount == 1, "RESERVATION_RECOVERY_REQUIRED")

    def publish(self, token, observed_pin):
        with self.db(write=True) as db:
            row = db.execute("SELECT target_pin FROM pending WHERE token=?", (token,)).fetchone()
            require(row is not None and row[0] == observed_pin, "RESERVATION_RECOVERY_REQUIRED")
            db.execute("INSERT INTO history(pin) VALUES (?)", (observed_pin,))
            db.execute("DELETE FROM pending WHERE token=?", (token,))


class WitnessedTrial(Trial):
    def __init__(self, directory, witness, **kwargs):
        super().__init__(directory, **kwargs)
        local_parent = self.path.parent.resolve()
        external_parent = witness.path.parent
        require(local_parent != external_parent
                and local_parent not in external_parent.parents
                and external_parent not in local_parent.parents,
                "SEPARATE_SYNTHETIC_WITNESS_DIRECTORY_REQUIRED")
        self.witness = witness

    @staticmethod
    def _pin(db):
        # Logical SQLite rows rather than file-page layout. Column values and row order
        # are fixed by the Stage 20 trial schema.
        return digest({
            "ledger": [tuple(row) for row in db.execute(
                "SELECT seq, hex(ticket), hex(raw), hex(sources) FROM generations ORDER BY seq")],
            "proposals": [tuple(row) for row in db.execute(
                "SELECT id, pin, hex(body) FROM proposals ORDER BY id")],
            "capacity": [tuple(row) for row in db.execute(
                "SELECT service, account, hex(body) FROM observations ORDER BY service, account")],
            "reservations": [tuple(row) for row in db.execute(
                "SELECT id, service, account, object_key, state, hex(body) FROM reservations ORDER BY id")],
            "events": [tuple(row) for row in db.execute(
                "SELECT seq, kind, hex(body) FROM events ORDER BY seq")],
        })

    def initialize(self, raw, catalog, sources=None):
        require(not any(self.witness.path.parent.iterdir()), "FRESH_WITNESS_DIRECTORY_REQUIRED")
        result = super().initialize(raw, catalog, sources)
        with super().db() as db:
            self.witness.initialize(self._pin(db))
        return result

    @contextmanager
    def db(self, write=False):
        with super().db(write=write) as db:
            pin = self._pin(db)
            if not write:
                self.witness.check(pin)
                yield db
                return

            token = self.witness.claim(pin)
            try:
                yield db
            except Exception:
                # An exception in the caller's transaction body reaches this before
                # SQLite attempts COMMIT, so both the claim and local changes can abort.
                self.witness.cancel_unprepared(token)
                raise
            self.witness.prepare(token, self._pin(db))
        # Any process exit from claim through publication leaves a durable pending entry.
        # Only observed committed local rows can move the external witness forward.
        with super().db() as committed:
            self.witness.publish(token, self._pin(committed))
