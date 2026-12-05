"""SQLite 存储：API 配置、标准库、提示词覆盖、历史记录。"""
import sqlite3
from datetime import datetime
from pathlib import Path

from . import prompts

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "workbench.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS api_configs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, base_url TEXT NOT NULL,
  api_key TEXT DEFAULT '', models TEXT DEFAULT '[]', model TEXT DEFAULT '',
  is_active INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS standards(
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL, category TEXT NOT NULL,
  content TEXT NOT NULL, note TEXT DEFAULT '', created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS prompts(category TEXT PRIMARY KEY, content TEXT NOT NULL, updated_at TEXT);
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, category TEXT, standard_id INTEGER,
  standard_name TEXT, files TEXT, page_ranges TEXT, mode TEXT, model TEXT, config_name TEXT,
  result TEXT, raw TEXT, fail_count INTEGER DEFAULT 0, partial_count INTEGER DEFAULT 0,
  total INTEGER DEFAULT 0, duration REAL, created_at TEXT);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def query(sql, args=()):
    c = connect()
    try:
        return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally:
        c.close()


def one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql, args=()):
    c = connect()
    try:
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def init():
    DATA_DIR.mkdir(exist_ok=True)
    UPLOAD_DIR.mkdir(exist_ok=True)
    c = connect()
    try:
        c.executescript(SCHEMA)
        if not c.execute("SELECT 1 FROM meta WHERE k='seeded'").fetchone():
            for s in prompts.SAMPLE_STANDARDS:
                c.execute(
                    "INSERT INTO standards(code,category,content,note,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (s["code"], s["category"], s["content"], s["note"], now(), now()))
            c.execute("INSERT INTO meta VALUES('seeded','1')")
        c.commit()
    finally:
        c.close()


def get_prompt(category):
    row = one("SELECT content FROM prompts WHERE category=?", (category,))
    return row["content"] if row else prompts.DEFAULT_PROMPTS[category]
