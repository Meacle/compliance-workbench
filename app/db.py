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
  text_only INTEGER DEFAULT 0,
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
  standard_name TEXT, standard_content TEXT DEFAULT '', files TEXT, file_refs TEXT DEFAULT '[]',
  page_ranges TEXT, mode TEXT, model TEXT, config_name TEXT,
  result TEXT, raw TEXT, reasoning TEXT DEFAULT '', fail_count INTEGER DEFAULT 0, partial_count INTEGER DEFAULT 0,
  total INTEGER DEFAULT 0, duration REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS doc_pages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, history_id INTEGER NOT NULL,
  file_id TEXT DEFAULT '', file_name TEXT NOT NULL, file_type TEXT DEFAULT 'pdf',
  page_no INTEGER NOT NULL, text TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_doc_pages_hid ON doc_pages(history_id, page_no);
CREATE TABLE IF NOT EXISTS chat_messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, history_id INTEGER NOT NULL,
  role TEXT NOT NULL, content TEXT NOT NULL, reasoning TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_chat_messages_hid ON chat_messages(history_id, id);
CREATE TABLE IF NOT EXISTS consistency_audits(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_no TEXT DEFAULT '', project TEXT DEFAULT '',
  carriers TEXT DEFAULT '[]', custom_fields TEXT DEFAULT '[]',
  model TEXT DEFAULT '', config_name TEXT DEFAULT '', mode TEXT DEFAULT 'text',
  result TEXT, raw TEXT DEFAULT '', reasoning TEXT DEFAULT '',
  conflict_count INTEGER DEFAULT 0, partial_count INTEGER DEFAULT 0, match_count INTEGER DEFAULT 0,
  duration REAL DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS visual_audits(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_no TEXT DEFAULT '', project TEXT DEFAULT '',
  files TEXT DEFAULT '[]', dimensions TEXT DEFAULT '[]', reference_text TEXT DEFAULT '',
  model TEXT DEFAULT '', config_name TEXT DEFAULT '',
  result TEXT, raw TEXT DEFAULT '', reasoning TEXT DEFAULT '',
  pass_count INTEGER DEFAULT 0, fail_count INTEGER DEFAULT 0,
  warning_count INTEGER DEFAULT 0, manual_verify_count INTEGER DEFAULT 0,
  duration REAL DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS feedback_rules(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  standard_name TEXT NOT NULL DEFAULT '*',
  category TEXT NOT NULL DEFAULT 'all',
  clause_pattern TEXT DEFAULT '',
  ai_misjudgment TEXT DEFAULT '',
  lab_rule TEXT NOT NULL,
  expected_tendency TEXT DEFAULT 'GUIDANCE',
  enabled INTEGER DEFAULT 1,
  hit_count INTEGER DEFAULT 0,
  created_at TEXT, updated_at TEXT);
CREATE INDEX IF NOT EXISTS idx_feedback_rules_cat ON feedback_rules(enabled, category);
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
        cfg_cols = {r[1] for r in c.execute("PRAGMA table_info(api_configs)").fetchall()}
        if "text_only" not in cfg_cols:
            c.execute("ALTER TABLE api_configs ADD COLUMN text_only INTEGER DEFAULT 0")
        cols = {r[1] for r in c.execute("PRAGMA table_info(history)").fetchall()}
        for col, ddl in (
            ("standard_content", "TEXT DEFAULT ''"),
            ("standard_ids", "TEXT DEFAULT '[]'"),
            ("order_no", "TEXT DEFAULT ''"),
            ("round", "INTEGER DEFAULT 1"),
            ("parent_id", "INTEGER"),
            ("file_refs", "TEXT DEFAULT '[]'"),
            ("reasoning", "TEXT DEFAULT ''"),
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


def save_doc_pages(history_id: int, pages: list[dict]):
    """按页码缓存核查文档的纯文本，供检查后“询问 AI”使用。"""
    c = connect()
    try:
        c.execute("DELETE FROM doc_pages WHERE history_id=?", (history_id,))
        ts = now()
        for p in pages:
            c.execute(
                "INSERT INTO doc_pages(history_id,file_id,file_name,file_type,page_no,text,created_at) VALUES(?,?,?,?,?,?,?)",
                (history_id, p.get("file_id", ""), p.get("file_name", ""), p.get("file_type", "pdf"),
                 int(p.get("page_no", 1)), p.get("text", ""), ts))
        c.commit()
    finally:
        c.close()


def get_doc_pages(history_id: int) -> list[dict]:
    return query(
        "SELECT file_id, file_name, file_type, page_no, text FROM doc_pages WHERE history_id=? ORDER BY id ASC",
        (history_id,))


def get_chat_messages(history_id: int) -> list[dict]:
    return query(
        "SELECT id, role, content, reasoning, created_at FROM chat_messages WHERE history_id=? ORDER BY id ASC",
        (history_id,))


def add_chat_message(history_id: int, role: str, content: str, reasoning: str = "") -> int:
    return execute(
        "INSERT INTO chat_messages(history_id,role,content,reasoning,created_at) VALUES(?,?,?,?,?)",
        (history_id, role, content, reasoning or "", now()))


def clear_chat_messages(history_id: int):
    execute("DELETE FROM chat_messages WHERE history_id=?", (history_id,))


def match_feedback_rules(standard_name: str, category: str, max_rules: int = 12) -> list[dict]:
    """按标准名与核查类别精准检索启用的人工纠偏先例（含通用 '*' 规则），严格限额防膨胀。"""
    rows = query(
        "SELECT * FROM feedback_rules WHERE enabled=1 AND (category='all' OR category=?) ORDER BY id DESC",
        (category,),
    )
    target = (standard_name or "").strip().lower()
    scored = []
    for r in rows:
        rs = (r.get("standard_name") or "").strip().lower()
        if not rs or rs == "*":
            prio = 0
        elif rs == target:
            prio = 2
        elif target and (rs in target or target in rs):
            prio = 1
        else:
            continue
        scored.append((prio, int(r.get("hit_count") or 0), r.get("updated_at") or "", int(r.get("id") or 0), r))
    scored.sort(key=lambda t: (t[0], t[1], t[2], t[3]), reverse=True)
    return [t[4] for t in scored[:max_rules]]


def increment_feedback_hits(rule_ids: list[int]):
    ids = [int(i) for i in (rule_ids or []) if i]
    if not ids:
        return
    c = connect()
    try:
        placeholders = ",".join("?" for _ in ids)
        c.execute(f"UPDATE feedback_rules SET hit_count=COALESCE(hit_count,0)+1 WHERE id IN ({placeholders})", ids)
        c.commit()
    finally:
        c.close()

