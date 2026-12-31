"""Append-only checkpoint storage. The read path opens the witness directly."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3


class WitnessError(ValueError):
    pass


class Witness:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @contextmanager
    def connect(self, mode):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=" + mode,
                                     uri=True, timeout=2)) as db:
            db.row_factory = sqlite3.Row
            yield db

    def initialize(self, genesis):
        # Never create a replacement witness on resume.
        with self.path.open("xb"):
            pass
        with self.connect("rw") as db, db:
            db.execute("""CREATE TABLE checkpoints (
                registry TEXT NOT NULL, epoch TEXT NOT NULL,
                generation INTEGER PRIMARY KEY, receipt_digest TEXT, updated_at TEXT NOT NULL
            )""")
            self._insert(db, genesis)

    @staticmethod
    def _insert(db, point):
        db.execute("INSERT INTO checkpoints VALUES (?, ?, ?, ?, ?)",
                   (point["registry"], point["epoch"], point["generation"], point["receipt_digest"],
                    datetime.now(timezone.utc).isoformat()))

    @staticmethod
    def _latest(db):
        row = db.execute("SELECT * FROM checkpoints ORDER BY generation DESC LIMIT 1").fetchone()
        if row is None:
            raise WitnessError("CHECKPOINT_MISSING")
        return dict(row)

    def read(self):
        with self.connect("ro") as db:
            return self._latest(db)

    def append(self, point, prior):
        with self.connect("rw") as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = self._latest(db)
            if matches(latest, point):
                return
            if not matches(latest, prior) or point["generation"] != latest["generation"] + 1:
                raise WitnessError("CHECKPOINT_DIVERGED")
            self._insert(db, point)


def matches(record, point):
    return all(record.get(field) == point[field] for field in
               ("registry", "epoch", "generation", "receipt_digest"))
