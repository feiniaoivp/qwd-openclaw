"""公共模块：路径、状态水位、SQLite(FTS5)入库、交易日判断、自选股读取。"""
import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import json, sqlite3, hashlib, re, datetime as dt
from pathlib import Path

ROOT = Path(os.environ.get("CORPUS_DIR", "~/corpus")).expanduser()
for _d in ("raw", "clean"):
    (ROOT / _d).mkdir(parents=True, exist_ok=True)
DB, STATE, WATCHLIST = ROOT / "index.db", ROOT / "state.json", ROOT / "watchlist.md"


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha(*parts):
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:16]


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(s):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1))


def db():
    con = sqlite3.connect(DB, timeout=60)  # busy_timeout 60s：避免与并发进程写锁冲突
    con.execute("PRAGMA busy_timeout=60000")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS docs(
      id TEXT PRIMARY KEY, kind TEXT, ticker TEXT, title TEXT,
      published_at TEXT, as_of TEXT, retrieved_at TEXT,
      source TEXT, source_level TEXT, url TEXT, path TEXT);
    CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
      id UNINDEXED, title, body, tokenize='trigram');
    CREATE INDEX IF NOT EXISTS i_kind ON docs(kind, ticker, published_at);
    CREATE TABLE IF NOT EXISTS signal_stats(
      code TEXT, tf TEXT, signal TEXT, horizon INT,
      n INT, win REAL, mean REAL, median REAL, plr REAL, p10 REAL,
      base_win REAL, base_mean REAL, win_lo REAL, win_hi REAL,
      n_recent INT, win_recent REAL, mean_recent REAL,
      bars INT, start_date TEXT, end_date TEXT, updated TEXT,
      PRIMARY KEY(code, tf, signal, horizon));
    """)
    return con


def save_doc(con, id, kind, title, body, ticker="", published_at="", as_of="",
             source="", source_level="", url=""):
    """写入 markdown(带元数据头) + 索引。同 id 重复写入是覆盖(幂等)。"""
    p = ROOT / "clean" / kind / (ticker or "_") / (re.sub(r"[^\w.-]", "_", id) + ".md")
    p.parent.mkdir(parents=True, exist_ok=True)
    head = (f"---\nid: {id}\nkind: {kind}\nticker: {ticker}\ntitle: {title}\n"
            f"published_at: {published_at}\nas_of: {as_of}\nretrieved_at: {now()}\n"
            f"source: {source}\nsource_level: {source_level}\nurl: {url}\n---\n\n")
    p.write_text(head + body, encoding="utf-8")
    con.execute("DELETE FROM docs WHERE id=?", (id,))
    con.execute("DELETE FROM docs_fts WHERE id=?", (id,))
    con.execute("INSERT INTO docs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (id, kind, ticker, title, published_at, as_of, now(), source,
                 source_level, url, str(p)))
    con.execute("INSERT INTO docs_fts VALUES(?,?,?)", (id, title, body))
    return p


def watchlist():
    """自选股 = 本仓 WATCHLIST SSOT(36只) + 行业从 memory/watchlist.md 解析。
    若 ~/corpus/watchlist.md 存在且含行业列，优先用其行业；否则行业为空。"""
    try:
        from analysis.fib_extension_scan import WATCHLIST as _WL
        codes = list(_WL.keys())
        names = {k: (v if isinstance(v, str) else v.get("name", "")) for k, v in _WL.items()}
    except Exception:
        codes, names = [], {}
    # 行业映射：优先 ~/corpus/watchlist.md，其次 memory/watchlist.md 表格第三列
    ind = {}
    for wl_path in (WATCHLIST, Path(WORKSPACE) / "memory" / "watchlist.md"):
        if not wl_path.exists():
            continue
        for line in wl_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("|"):
                cells = [c.strip().strip("*") for c in line.split("|")]
                if len(cells) >= 4 and re.fullmatch(r"\d{6}", cells[1]):
                    ind.setdefault(cells[1], cells[3].split("**")[0].strip())
            else:
                f = [x for x in re.split(r"[\s|,，]+", line) if x]
                if f and re.fullmatch(r"\d{6}", f[0]) and len(f) >= 3:
                    ind.setdefault(f[0], f[2])
    out = [{"code": c, "name": names.get(c, ""), "industry": ind.get(c, "")} for c in codes]
    # 兜底：若 WATCHLIST 不可用，退回读 watchlist.md
    if not out and WATCHLIST.exists():
        for line in WATCHLIST.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            f = [x for x in re.split(r"[\s|,，]+", line) if x]
            if f and re.fullmatch(r"\d{6}", f[0]):
                out.append({"code": f[0], "name": f[1] if len(f) > 1 else "",
                            "industry": f[2] if len(f) > 2 else ""})
    return out


def is_trade_day(d=None):
    """交易日判定 SSOT：委托给 analysis.service.is_trading_day（本仓唯一事实来源）。"""
    from analysis.service import is_trading_day as _itd
    return bool(_itd(d))
