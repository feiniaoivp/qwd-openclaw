#!/usr/bin/env python3
"""
新闻语料库向量化核心模块（P0: news corpus vector index）。

把 data/news/knowledge_base.md 按「日期 section + 单条新闻」切 chunk，
调用本地 embedding 服务（127.0.0.1:8080, BAAI/bge-m3）向量化，
存 SQLite（元数据+文本）+ .npy（向量矩阵），支持增量更新与语义检索。

设计要点：
- chunk 元数据带 date/mode/section/symbols，检索时可过滤
- 增量：以 chunk_id = sha1(date|mode|title|body[:200]) 稳定命中，避免重复
- 降级：embedding 服务不可达时检索退化为关键词匹配（fail-safe，可见告警）
- 网络调用全部带超时（net_guard 铁律）
"""
import os
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hashlib
import json
import logging
import re
import sqlite3
import time
import urllib.request
from datetime import datetime, date
from typing import Optional

import numpy as np

log = logging.getLogger(__name__)

# ── 路径常量 ──────────────────────────────────────────────
KB_PATH = os.path.join(WORKSPACE, "data/news/knowledge_base.md")
RAW_DIR = os.path.join(WORKSPACE, "data/news/raw")
CORPUS_DIR = os.path.join(WORKSPACE, "data/news_corpus")
DB_PATH = os.path.join(CORPUS_DIR, "corpus.db")
VEC_PATH = os.path.join(CORPUS_DIR, "vectors.npy")
META_PATH = os.path.join(CORPUS_DIR, "index_meta.json")

EMBED_URL = os.getenv("EMBED_URL", "http://127.0.0.1:8080/v1/embeddings")
EMBED_MODEL = "BAAI/bge-m3"
EMBED_TIMEOUT = 120  # 秒（bge-m3 长文本批处理较慢）
EMBED_BATCH = 16     # 每批向量化条数（text 已截 2000，batch 16 在 120s 内可完成）
EMBED_RETRY = 3      # 单 batch 失败重试次数

os.makedirs(CORPUS_DIR, exist_ok=True)

# ── 交易日 SSOT ───────────────────────────────────────────
from analysis.service import is_trading_day  # noqa: E402
from analysis.safe_write import backup_atomic_write


# ── KB 解析 ──────────────────────────────────────────────
_DATE_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2}) (盘前|盘后)")
_SECTION_RE = re.compile(r"^[📌🏛📰]?\s*\*\*(宏观/行业政策|关注股公告|个股新闻速览|新闻/舆情抓取简报)\*\*")
_STOCK_RE = re.compile(r"\*\*([A-Za-z\u4e00-\u9fa5]+)\((\d{6})\)\*\*")
# KB 条目以 "• " 或 "- " 开头（新闻标题行）
_ITEM_RE = re.compile(r"^[•\-]\s+(?![-•])(.+)$")


def parse_knowledge_base(path: str = KB_PATH) -> list[dict]:
    """把 knowledge_base.md 切分成 chunk 列表。

    每个 chunk: {chunk_id, date, mode, section, symbols, title, body, source}
    - 顶部「认知决策网络」区域单独成 chunk（section=cognition）
    - 每个日期 section 内，每条新闻（• 标题 + 缩进内容）一个 chunk
    """
    if not os.path.exists(path):
        log.warning(f"KB 不存在: {path}")
        return []

    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()

    chunks: list[dict] = []
    cur_date, cur_mode, cur_section = "", "", "cognition"
    buf_title: Optional[str] = None
    buf_lines: list[str] = []
    buf_symbols: list[str] = []

    def _flush():
        nonlocal buf_title, buf_lines, buf_symbols
        if buf_title is None:
            return
        body = "\n".join(buf_lines).strip()
        text = f"{buf_title}\n{body}" if body else buf_title
        cid = hashlib.sha1(f"{cur_date}|{cur_mode}|{buf_title}|{body[:200]}".encode()).hexdigest()[:16]
        chunks.append({
            "chunk_id": cid,
            "date": cur_date,
            "mode": cur_mode,
            "section": cur_section,
            "symbols": list(dict.fromkeys(buf_symbols)),
            "title": buf_title.strip(),
            "body": body,
            "text": text[:600],  # 向量化截断（标题+导语含核心语义；检索仍用完整 body）
            "source": f"knowledge_base.md#{cur_date}{cur_mode}",
        })
        buf_title, buf_lines, buf_symbols = None, [], []

    for line in lines:
        m = _DATE_RE.match(line)
        if m:
            _flush()
            cur_date, cur_mode = m.group(1), m.group(2)
            cur_section = "news"
            continue
        if cur_date == "" and line.startswith("## "):
            # 认知决策网络等顶部区域
            _flush()
            cur_section = "cognition"
            buf_title = line.lstrip("# ").strip()
            continue
        sm = _SECTION_RE.search(line)
        if sm and cur_date:
            _flush()
            cur_section = sm.group(1)
            continue
        if cur_date == "":
            # 认知区内容
            if buf_title is not None and line.strip():
                buf_lines.append(line)
                for sym in re.findall(r"\[\[([A-Za-z\u4e00-\u9fa5]+)\(?(\d{6})", line):
                    buf_symbols.append(sym[1])
            continue
        # 个股小节 **名称(代码)**:
        stm = _STOCK_RE.search(line)
        if stm and cur_section == "个股新闻速览":
            _flush()
            buf_title = line.strip().lstrip("*").strip()
            buf_symbols.append(stm.group(2))
            continue
        im = _ITEM_RE.match(line)
        if im and cur_date:
            _flush()
            buf_title = im.group(1).strip()
            # 标题里带股票代码
            for sym in re.findall(r"[（(]([0-9]{6})[)）]", line):
                buf_symbols.append(sym)
            continue
        # 普通内容行归入当前条目
        if buf_title is not None:
            buf_lines.append(line)
            for sym in re.findall(r"[（(]([0-9]{6})[)）]", line):
                buf_symbols.append(sym)

    _flush()
    log.info(f"KB 解析出 {len(chunks)} 个 chunk（{path}）")
    return chunks


# ── Embedding 客户端 ─────────────────────────────────────
def embed_texts(texts: list[str]) -> np.ndarray:
    """调本地 embedding 服务，返回 (n, dim) float32 矩阵。带超时 + 重试，失败抛异常。"""
    if not texts:
        return np.zeros((0, 1024), dtype=np.float32)
    last_err = None
    for attempt in range(1, EMBED_RETRY + 1):
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(
                    EMBED_URL,
                    data=json.dumps({"input": texts, "model": EMBED_MODEL}).encode(),
                    headers={"Content-Type": "application/json"},
                ),
                timeout=EMBED_TIMEOUT,
            )
            data = json.loads(resp.read())
            vecs = [e["embedding"] for e in data["data"]]
            return np.array(vecs, dtype=np.float32)
        except Exception as e:
            last_err = e
            log.warning(f"embed batch 失败 (attempt {attempt}/{EMBED_RETRY}): {e}")
            time.sleep(2 * attempt)
    raise RuntimeError(f"embed_texts 全部重试失败: {last_err}")


def embed_available() -> bool:
    try:
        embed_texts(["ping"])
        return True
    except Exception as e:
        log.warning(f"embedding 服务不可达: {e}")
        return False


# ── SQLite 存储层 ────────────────────────────────────────
def _init_db() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY,
            date TEXT,
            mode TEXT,
            section TEXT,
            symbols TEXT,
            title TEXT,
            body TEXT,
            text TEXT,
            source TEXT,
            vec_idx INTEGER
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_date ON chunks(date)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_symbols ON chunks(symbols)")
    db.commit()
    return db


def load_corpus() -> tuple[list[dict], np.ndarray]:
    """加载已有语料：返回 (chunks, vectors)。无索引时返回空。"""
    if not os.path.exists(DB_PATH) or not os.path.exists(VEC_PATH):
        return [], np.zeros((0, 1024), dtype=np.float32)
    db = _init_db()
    rows = db.execute(
        "SELECT chunk_id,date,mode,section,symbols,title,body,text,source,vec_idx FROM chunks ORDER BY vec_idx"
    ).fetchall()
    chunks = [
        {"chunk_id": r[0], "date": r[1], "mode": r[2], "section": r[3],
         "symbols": json.loads(r[4] or "[]"), "title": r[5], "body": r[6],
         "text": r[7], "source": r[8], "vec_idx": r[9]}
        for r in rows
    ]
    vecs = np.load(VEC_PATH)
    db.close()
    return chunks, vecs


def save_corpus(chunks: list[dict], vecs: np.ndarray):
    """全量写回（重建模式）。chunks 与 vecs 行对齐。"""
    db = _init_db()
    db.execute("DELETE FROM chunks")
    for i, c in enumerate(chunks):
        db.execute(
            "INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?)",
            (c["chunk_id"], c["date"], c["mode"], c["section"],
             json.dumps(c.get("symbols", []), ensure_ascii=False),
             c["title"], c.get("body", ""), c["text"], c["source"], i),
        )
    db.commit()
    db.close()
    np.save(VEC_PATH, vecs.astype(np.float32))
    meta = {
        "built_at": datetime.now().isoformat(),
        "n_chunks": len(chunks),
        "embed_model": EMBED_MODEL,
        "kb_path": KB_PATH,
    }
    backup_atomic_write(META_PATH, meta, indent=2, ensure_ascii=False)


def incremental_update() -> dict:
    """增量更新：解析 KB，与已有 chunk_id 对比，只向量化新增部分。"""
    t0 = time.time()
    new_chunks = parse_knowledge_base()
    if not new_chunks:
        return {"status": "empty_kb", "added": 0}

    existing, old_vecs = load_corpus()
    existing_ids = {c["chunk_id"] for c in existing}

    to_add = [c for c in new_chunks if c["chunk_id"] not in existing_ids]
    # 也检测已有 chunk 文本是否变化（body 变了重新向量化）
    existing_map = {c["chunk_id"]: c for c in existing}
    changed = [c for c in new_chunks
               if c["chunk_id"] in existing_ids and c["text"] != existing_map[c["chunk_id"]]["text"]]

    log.info(f"KB 共 {len(new_chunks)} chunk，新增 {len(to_add)}，变化 {len(changed)}，存量 {len(existing)}")

    if not to_add and not changed:
        return {"status": "up_to_date", "added": 0, "changed": 0, "total": len(existing)}

    if not embed_available():
        return {"status": "embed_unavailable", "added": 0, "would_add": len(to_add) + len(changed)}

    # 重建：旧 + 新合并后全量重向量化（简单可靠；chunk 数千级时足够快）
    rebuild_ids = {c["chunk_id"] for c in changed}
    merged = [c for c in existing if c["chunk_id"] not in rebuild_ids] + to_add + changed
    # 去重保序
    seen = set()
    final = []
    for c in merged:
        if c["chunk_id"] not in seen:
            seen.add(c["chunk_id"])
            final.append(c)
    final.sort(key=lambda c: (c["date"], c["mode"], c["title"]))

    log.info(f"重建索引：{len(final)} chunks，开始向量化...")
    all_vecs = []
    for i in range(0, len(final), EMBED_BATCH):
        batch = final[i:i + EMBED_BATCH]
        vecs = embed_texts([c["text"] for c in batch])
        all_vecs.append(vecs)
        if (i // EMBED_BATCH) % 25 == 0:
            log.info(f"  向量化进度 {i + len(batch)}/{len(final)} ({(i+len(batch))/len(final)*100:.0f}%)")
    vecs = np.vstack(all_vecs) if all_vecs else np.zeros((0, 1024), dtype=np.float32)

    save_corpus(final, vecs)
    dur = time.time() - t0
    log.info(f"✅ 索引构建完成：{len(final)} chunks，耗时 {dur:.1f}s")
    return {"status": "ok", "added": len(to_add), "changed": len(changed),
            "total": len(final), "duration_s": round(dur, 1)}


# ── 检索接口 ─────────────────────────────────────────────
def search_news(
    query: str,
    top_k: int = 10,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    symbols: Optional[list[str]] = None,
    sections: Optional[list[str]] = None,
) -> list[dict]:
    """语义检索新闻语料。返回按相似度排序的结果列表。

    参数过滤：date_from/date_to（YYYY-MM-DD）、symbols（股票代码列表）、sections（section 名）。
    embedding 不可用时退化为关键词匹配。
    """
    chunks, vecs = load_corpus()
    if not chunks:
        return [{"error": "corpus empty — run build first"}]

    # 过滤
    idxs = list(range(len(chunks)))
    if date_from:
        idxs = [i for i in idxs if chunks[i]["date"] >= date_from]
    if date_to:
        idxs = [i for i in idxs if chunks[i]["date"] <= date_to]
    if symbols:
        symset = set(symbols)
        idxs = [i for i in idxs if symset & set(chunks[i].get("symbols", []))]
    if sections:
        secset = set(sections)
        idxs = [i for i in idxs if chunks[i]["section"] in secset]
    if not idxs:
        return []

    try:
        qvec = embed_texts([query])[0]
        sub = vecs[idxs]
        # 归一化余弦
        qn = qvec / (np.linalg.norm(qvec) + 1e-9)
        sn = sub / (np.linalg.norm(sub, axis=1, keepdims=True) + 1e-9)
        sims = sn @ qn
        order = np.argsort(-sims)[:top_k]
        results = []
        for rank, oi in enumerate(order):
            i = idxs[oi]
            c = chunks[i]
            results.append({
                "rank": rank + 1,
                "score": round(float(sims[oi]), 4),
                "chunk_id": c["chunk_id"],
                "date": c["date"],
                "mode": c["mode"],
                "section": c["section"],
                "symbols": c.get("symbols", []),
                "title": c["title"],
                "body": c.get("body", "")[:500],
                "source": c["source"],
            })
        return results
    except Exception as e:
        log.warning(f"向量检索失败，退化为关键词匹配: {e}")
        # 关键词降级
        qwords = set(re.findall(r"[\u4e00-\u9fa5a-zA-Z0-9]+", query.lower()))
        scored = []
        for i in idxs:
            c = chunks[i]
            text = (c["title"] + " " + c.get("body", "")).lower()
            hits = sum(1 for w in qwords if w in text)
            if hits > 0:
                scored.append((hits, i))
        scored.sort(reverse=True)
        results = []
        for rank, (hits, i) in enumerate(scored[:top_k]):
            c = chunks[i]
            results.append({
                "rank": rank + 1,
                "score": hits,
                "mode_fallback": "keyword",
                "chunk_id": c["chunk_id"],
                "date": c["date"], "mode": c["mode"], "section": c["section"],
                "symbols": c.get("symbols", []),
                "title": c["title"],
                "body": c.get("body", "")[:500],
                "source": c["source"],
            })
        return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="增量构建索引")
    ap.add_argument("--search", type=str, help="检索 query")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--date-from", type=str, default=None)
    ap.add_argument("--date-to", type=str, default=None)
    ap.add_argument("--symbols", type=str, default=None, help="逗号分隔股票代码")
    args = ap.parse_args()

    if args.build:
        r = incremental_update()
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif args.search:
        syms = args.symbols.split(",") if args.symbols else None
        results = search_news(args.search, top_k=args.top_k,
                              date_from=args.date_from, date_to=args.date_to, symbols=syms)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        ap.print_help()
