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
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_no TEXT NOT NULL UNIQUE COLLATE NOCASE,
  project TEXT DEFAULT '', note TEXT DEFAULT '', created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_no TEXT DEFAULT '', round INTEGER DEFAULT 1, parent_id INTEGER,
  project TEXT, category TEXT, standard_id INTEGER, standard_ids TEXT DEFAULT '[]',
  standard_name TEXT, standard_content TEXT DEFAULT '', files TEXT, page_ranges TEXT, mode TEXT, model TEXT, config_name TEXT,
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
        cols = {r[1] for r in c.execute("PRAGMA table_info(history)").fetchall()}
        for col, ddl in (
            ("standard_content", "TEXT DEFAULT ''"),
            ("standard_ids", "TEXT DEFAULT '[]'"),
            ("order_no", "TEXT DEFAULT ''"),
            ("round", "INTEGER DEFAULT 1"),
            ("parent_id", "INTEGER"),
        ):
            if col not in cols:
                c.execute(f"ALTER TABLE history ADD COLUMN {col} {ddl}")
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


def upsert_order(order_no: str, project: str = "", note: str = ""):
    """按单号（不区分大小写）归并，确保同一单号下说明书与标签不会拆成两个单号。"""
    order_no = order_no.strip()
    project = (project or "").strip()
    row = one("SELECT * FROM orders WHERE order_no=?", (order_no,))
    if row:
        new_proj = project or row["project"]
        execute("UPDATE orders SET project=?, updated_at=? WHERE id=?", (new_proj, now(), row["id"]))
        return row["order_no"]
    execute("INSERT INTO orders(order_no,project,note,created_at,updated_at) VALUES(?,?,?,?,?)",
            (order_no, project, (note or "").strip(), now(), now()))
    return order_no
