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


# P1 来源分级：T1=官方一手(交易所/巨潮/政府/央行公告原文)，T2=主流持牌媒体(财联社/证券时报/上证报等)，
# T3=券商研报/自媒体/二手转述，T0=本地计算/派生(derived)。source_level 保留 official/media/derived 语义，
# source_tier 在其上再细分一级，供检索过滤与可信度加权。
TIER_MAP = {
    "巨潮资讯": "T1", "上交所": "T1", "深交所": "T1", "北交所": "T1",
    "国务院": "T1", "证监会": "T1", "央行": "T1", "人民银行": "T1", "财政部": "T1",
    "发改委": "T1", "工信部": "T1", "国资委": "T1", "交易所": "T1", "交易所公告": "T1",
    "财联社电报": "T2", "财联社": "T2", "证券时报": "T2", "上海证券报": "T2",
    "中国证券报": "T2", "第一财经": "T2", "东方财富": "T2",
}
TIER_BY_LEVEL = {"official": "T1", "media": "T2", "derived": "T0"}


def tier_of(source="", source_level=""):
    """由 source 名称查 TIER_MAP，查不到回退到 source_level 映射。"""
    if source in TIER_MAP:
        return TIER_MAP[source]
    return TIER_BY_LEVEL.get(source_level, "T3")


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
    # P1 迁移：老库补 source_tier 列
    cols = {r[1] for r in con.execute("PRAGMA table_info(docs)").fetchall()}
    if "source_tier" not in cols:
        con.execute("ALTER TABLE docs ADD COLUMN source_tier TEXT")
        for r in con.execute("SELECT id, source, source_level FROM docs").fetchall():
            con.execute("UPDATE docs SET source_tier=? WHERE id=?", (tier_of(r[1], r[2]), r[0]))
        con.commit()
    return con


def save_doc(con, id, kind, title, body, ticker="", published_at="", as_of="",
             source="", source_level="", url="", source_tier=""):
    """写入 markdown(带元数据头) + 索引。同 id 重复写入是覆盖(幂等)。
    source_tier 缺省时由 tier_of(source, source_level) 自动派生。"""
    if not source_tier:
        source_tier = tier_of(source, source_level)
    p = ROOT / "clean" / kind / (ticker or "_") / (re.sub(r"[^\w.-]", "_", id) + ".md")
    p.parent.mkdir(parents=True, exist_ok=True)
    head = (f"---\nid: {id}\nkind: {kind}\nticker: {ticker}\ntitle: {title}\n"
            f"published_at: {published_at}\nas_of: {as_of}\nretrieved_at: {now()}\n"
            f"source: {source}\nsource_level: {source_level}\nsource_tier: {source_tier}\nurl: {url}\n---\n\n")
    p.write_text(head + body, encoding="utf-8")
    con.execute("DELETE FROM docs WHERE id=?", (id,))
    con.execute("DELETE FROM docs_fts WHERE id=?", (id,))
    con.execute("INSERT INTO docs(id,kind,ticker,title,published_at,as_of,retrieved_at,source,source_level,url,path,source_tier) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (id, kind, ticker, title, published_at, as_of, now(), source,
                 source_level, url, str(p), source_tier))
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


# P3 检索 SSOT：FTS5 trigram 分词器要求 token >=3 字符，2 字中文词无法成 trigram 会永久零命中。
# 混合策略：>=3 字的词走 FTS MATCH 召回，<3 字的词用 LIKE 在 title/body 上过滤。
DOC_COLS = "d.id,d.kind,d.ticker,d.title,d.published_at,d.as_of,d.source,d.source_level,d.source_tier,d.path"


def _split_terms(q):
    """把查询拆成检索词：空格分词 + 连续中英文混合串拆成「中文片段/英文词」两类子串，
    避免 'KDJ金叉' 这种无空格混合串在 trigram 下整串成短语导致零命中。"""
    raw = [t for t in (q or "").split() if t]
    terms = []
    for t in raw:
        # 按「连续中文」与「连续非中文」切块
        for piece in re.findall(r"[\u4e00-\u9fff]+|[^\u4e00-\u9fff]+", t):
            piece = piece.strip()
            if piece:
                terms.append(piece)
    return terms


def search_docs(con, q, kind=None, ticker=None, since=None, tier=None, limit=8):
    """统一检索入口。返回 docs 行列表(与 search.py/corpus_tool.py/eval_retrieval.py 共用)。
    >=3 字词走 FTS MATCH，<3 字词走 LIKE；多词默认 AND（命中全部词），命中为空时
    退化为 OR（命中任一词），保证召回。"""
    terms = _split_terms(q)
    long_t = [t for t in terms if len(t) >= 3]
    short_t = [t for t in terms if len(t) < 3]

    def _build(match_expr, short_list):
        conds, params = [], []
        frm = "docs d"
        if match_expr:
            frm = "docs_fts f JOIN docs d ON d.id=f.id"
            conds.append("docs_fts MATCH ?"); params.append(match_expr)
        for t in short_list:
            conds.append("(d.title LIKE ? OR EXISTS(SELECT 1 FROM docs_fts f2 WHERE f2.id=d.id AND f2.body LIKE ?))")
            params += [f"%{t}%", f"%{t}%"]
        for col, v in (("d.kind", kind), ("d.ticker", ticker), ("d.source_tier", tier)):
            if v:
                conds.append(f"{col}=?"); params.append(v)
        if since:
            conds.append("d.published_at>=?"); params.append(since)
        # 排序：有 FTS 召回时 title 命中任一查询词的文档优先（title 命中加权），
        # 其余按 rank；无 FTS 时按时间倒序
        if match_expr:
            # CASE 非聚合，可求和：title 命中几个查询词就加几分
            title_boost = "(" + " + ".join(
                "CASE WHEN d.title LIKE ? THEN 1 ELSE 0 END" for _ in terms) + ") DESC, rank"
            params = params[:1] + [f"%{t}%" for t in terms] + params[1:]
            order = "ORDER BY " + title_boost
        else:
            order = "ORDER BY d.published_at DESC"
        sql = f"SELECT {DOC_COLS} FROM {frm}" + (" WHERE " + " AND ".join(conds) if conds else "") + \
              f" {order} LIMIT ?"
        return con.execute(sql, params + [limit]).fetchall()

    def _fts_expr(ts):
        return " ".join('"' + t.replace('"', "") + '"' for t in ts) if ts else ""

    rows = _build(_fts_expr(long_t), short_t)
    if not rows and terms:  # AND 全空 -> 退化 OR 召回
        or_parts = ["docs_fts MATCH ?"] * 0  # 占位，实际用 IN 子查询
        like_conds, like_params = [], []
        for t in terms:
            like_conds.append("(d.title LIKE ? OR EXISTS(SELECT 1 FROM docs_fts f2 WHERE f2.id=d.id AND f2.body LIKE ?))")
            like_params += [f"%{t}%", f"%{t}%"]
        extra, extra_p = [], []
        for col, v in (("d.kind", kind), ("d.ticker", ticker), ("d.source_tier", tier)):
            if v:
                extra.append(f"{col}=?"); extra_p.append(v)
        if since:
            extra.append("d.published_at>=?"); extra_p.append(since)
        conds = ["(" + " OR ".join(like_conds) + ")"] + extra
        sql = f"SELECT {DOC_COLS} FROM docs d WHERE " + " AND ".join(conds) + \
              " ORDER BY d.published_at DESC LIMIT ?"
        rows = con.execute(sql, like_params + extra_p + [limit]).fetchall()
    return rows
