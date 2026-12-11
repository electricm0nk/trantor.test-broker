"""SQLite persistence for machines, leases, finished-lease durations and job markers."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS machines (name TEXT PRIMARY KEY, tier TEXT NOT NULL, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS leases (
  id TEXT PRIMARY KEY, machine TEXT NOT NULL, kind TEXT NOT NULL, tier TEXT NOT NULL,
  holder TEXT, project TEXT, started REAL NOT NULL, expires REAL NOT NULL, cap REAL NOT NULL,
  warned INTEGER NOT NULL DEFAULT 0, extended INTEGER NOT NULL DEFAULT 0, output_at REAL,
  ended REAL, end_reason TEXT);
CREATE TABLE IF NOT EXISTS durations (kind TEXT NOT NULL, tier TEXT NOT NULL, seconds REAL NOT NULL);
CREATE TABLE IF NOT EXISTS caps (kind TEXT NOT NULL, tier TEXT NOT NULL, seconds REAL NOT NULL,
  PRIMARY KEY (kind, tier));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value REAL NOT NULL);
"""


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def all(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def run(self, sql, *args):
        with self.db:
            self.db.execute(sql, args)
