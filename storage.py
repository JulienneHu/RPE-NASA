"""Ratings are saved to a local SQLite file (data/ratings.db)."""
import sqlite3
from pathlib import Path

import pandas as pd

TLX_KEYS = ["mental", "physical", "temporal", "performance", "effort", "frustration"]
TLX_COLS = [f"NASA_{k.capitalize()}" for k in TLX_KEYS]
# column order = export order (one row per task)
COLUMNS = ["participant_id", "session", "task", "RPE", *TLX_COLS, "base_task", "is_retake", "saved_at"]
INT_COLS = ["RPE", *TLX_COLS, "is_retake"]
KEY = ["participant_id", "session", "task"]


def _tidy(df):
    df = df.reindex(columns=COLUMNS)
    for c in INT_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    return df.sort_values(["participant_id", "session", "saved_at"]).reset_index(drop=True)


class SQLiteStore:
    label = "local database (data/ratings.db)"

    def __init__(self, path):
        self.path = Path(path)

    def _con(self):
        self.path.parent.mkdir(exist_ok=True)
        con = sqlite3.connect(self.path)
        con.execute(
            f"""CREATE TABLE IF NOT EXISTS ratings (
                participant_id TEXT NOT NULL, session TEXT NOT NULL, task TEXT NOT NULL,
                base_task TEXT NOT NULL, is_retake INTEGER NOT NULL DEFAULT 0, RPE INTEGER NOT NULL,
                {", ".join(c + " INTEGER NOT NULL" for c in TLX_COLS)},
                saved_at TEXT NOT NULL, PRIMARY KEY (participant_id, session, task))"""
        )
        return con

    def load_all(self):
        with self._con() as con:
            return _tidy(pd.read_sql_query("SELECT * FROM ratings", con))

    def save(self, rec):
        with self._con() as con:
            con.execute(
                f"INSERT OR REPLACE INTO ratings ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                [rec[c] for c in COLUMNS],
            )
