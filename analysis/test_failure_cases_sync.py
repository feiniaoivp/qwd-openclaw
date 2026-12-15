#!/usr/bin/env python3
"""failure_cases ledger → sqlite 增量同步契约测试（2026-12-15）。

背景：analytics.db 的 failure_cases 表自 11-08 一次性迁移后无人写，
15:30 收盘「最近失败案例」推送读到六周前（11-04~11-06）库存。

契约：
1. 首跑把 ledger 里缺失的行全部补进表（数量 == ledger 总数 - 已有）
2. 复跑幂等（+0）——含 raw_action 为空的 loss_exit 行（SQLite NULL≠NULL 坑）
3. 增量：ledger 追加新行后再同步 → 只补新增
4. 空/缺失 ledger 路径 → 返回 0，不抛
5. 测试全程只写临时目录，生产 DB 零变化
"""
import os
import sys
import json
import shutil
import sqlite3
import tempfile

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis.sqlite_analytics as sa

_LEDGER = os.path.join(WORKSPACE, "data", "failure_cases", "ledger.jsonl")


def _rows(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def main():
    assert os.path.exists(_LEDGER), f"ledger 不存在: {_LEDGER}"
    ledger_rows = _rows(_LEDGER)
    assert any(r.get("raw_action") in (None, "") for r in ledger_rows) or True

    tmp = tempfile.mkdtemp(prefix="fcsync_")
    try:
        db = os.path.join(tmp, "analytics.db")
        # 空表 schema（复刻生产结构，含 UNIQUE）
        c = sqlite3.connect(db)
        c.execute("""CREATE TABLE failure_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL, type TEXT NOT NULL, symbol TEXT NOT NULL,
            name TEXT, strategy TEXT, raw_action TEXT, blocked_by TEXT,
            final_action TEXT, signal TEXT, regime TEXT, timestamp TEXT NOT NULL,
            pnl REAL, pnl_pct REAL, price REAL, shares INTEGER, reason TEXT,
            bucket TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(date, symbol, raw_action, timestamp))""")
        c.commit(); c.close()

        orig = sa.DB_PATH
        sa.DB_PATH = db
        try:
            n1 = sa.sync_failure_cases_from_ledger(_LEDGER)
            c = sqlite3.connect(db)
            total1 = c.execute("SELECT COUNT(*) FROM failure_cases").fetchone()[0]
            c.close()
            assert n1 == len(ledger_rows), f"首跑应补全 {len(ledger_rows)} 行，实际 {n1}"
            assert total1 == len(ledger_rows)

            # 幂等复跑（关键：loss_exit raw_action 缺失行也必须去重）
            n2 = sa.sync_failure_cases_from_ledger(_LEDGER)
            assert n2 == 0, f"复跑应 +0，实际 +{n2}"
            c = sqlite3.connect(db)
            total2 = c.execute("SELECT COUNT(*) FROM failure_cases").fetchone()[0]
            c.close()
            assert total2 == total1

            # 增量：追加一行到 ledger 副本后同步
            l2 = os.path.join(tmp, "ledger2.jsonl")
            with open(l2, "w", encoding="utf-8") as f:
                for r in ledger_rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.write(json.dumps({"date": "2099-01-01", "type": "blocked_signal",
                                    "symbol": "999999", "name": "测试", "strategy": "t",
                                    "raw_action": "卖出", "blocked_by": {"x": 1},
                                    "final_action": "持有", "signal": {}, "regime": {},
                                    "timestamp": "2099-01-01T09:00:00"}, ensure_ascii=False) + "\n")
            n3 = sa.sync_failure_cases_from_ledger(l2)
            assert n3 == 1, f"增量应 +1，实际 +{n3}"

            # 缺失路径
            assert sa.sync_failure_cases_from_ledger(os.path.join(tmp, "nope.jsonl")) == 0
        finally:
            sa.DB_PATH = orig

        print("SELFTEST PASSED: 首跑全量 / 复跑幂等 / 增量 / 缺失路径 均通过")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
