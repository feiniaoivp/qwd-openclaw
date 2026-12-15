#!/usr/bin/env python3
"""execution_audit json→sqlite kind 字段契约测试（2026-12-15）。

背景：execution_audit.py 的 actionable 列表自 12-08 口径修正后混有 kind='buy'
的行（买入裁决），但 migrate_execution_audit 把 actionable 全部硬编码为
kind="sell" → 48 条买入行全被标成 sell，审计看板 kind 分布和行语义失真
（12-14 两行 kind=sell 但 action=买入）。

契约：
1. actionable 的 kind 按源 json 落库（buy 保留 buy，缺省才 fallback sell）
2. blocked_buys 仍为 kind=buy
3. 旧错标行（同 date 的 kind='sell' 脏行）被清掉，不残留双份
4. 复跑幂等（行数不变）
5. 测试全程只写临时目录，生产 DB 零变化
"""
import os
import sys
import json
import sqlite3
import tempfile

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

sys.path.insert(0, os.path.join(WORKSPACE, "scripts"))
import migrate_to_sqlite as mig  # noqa: E402

_SCHEMA = """
CREATE TABLE execution_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    kind TEXT NOT NULL,
    symbol TEXT NOT NULL,
    name TEXT,
    action TEXT,
    stop_loss REAL,
    executed INTEGER NOT NULL DEFAULT 0,
    status TEXT,
    reason TEXT,
    n_actionable INTEGER,
    n_executed INTEGER,
    execution_rate REAL,
    verdict TEXT,
    held_marker TEXT,
    held_marker_quality TEXT,
    signal_basis TEXT,
    generated_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date, symbol, kind, action)
)
"""

_DAY = {
    "date": "2026-12-14",
    "n_actionable": 2, "n_executed": 0, "execution_rate": 0.0, "verdict": "v",
    "held_marker": {"300124": 52.52}, "held_marker_quality": "reliable",
    "signal_basis": {"prev_trading_day": "2026-12-11"}, "generated_at": "2026-12-14 21:48:13",
    "actionable": [
        {"kind": "buy", "symbol": "300124", "name": "汇川技术", "action": "买入",
         "executed": False, "status": "已执行(意向已成交)", "reason": "r"},
        # 缺 kind 字段 → fallback sell（兼容老格式）
        {"symbol": "600001", "name": "老格式", "action": "减仓",
         "executed": False, "status": "未执行-纪律未执行", "reason": "r"},
    ],
    "blocked_buys": [
        {"symbol": "600660", "name": "福耀玻璃", "action": "积极买入",
         "status": "未执行-无执行通道", "reason": "r"},
    ],
}


def main():
    tmp = tempfile.mkdtemp(prefix="eakind_")
    orig_ws, orig_db = mig.WORKSPACE, mig.DB_PATH
    try:
        mig.WORKSPACE = tmp
        mig.DB_PATH = os.path.join(tmp, "data", "analytics.db")
        os.makedirs(os.path.dirname(mig.DB_PATH), exist_ok=True)
        c = sqlite3.connect(mig.DB_PATH)
        c.execute(_SCHEMA)
        c.commit()
        # 预埋一条旧错标行（kind=sell，同 date/symbol/action）→ 重灌后必须被清掉
        c.execute(
            "INSERT INTO execution_audit (date,kind,symbol,name,action,status) VALUES (?,?,?,?,?,?)",
            ("2026-12-14", "sell", "300124", "汇川技术", "买入", "已执行(意向已成交)"),
        )
        c.commit()
        c.close()

        day_file = os.path.join(tmp, "data", "execution_audit", "execution_audit_2026-12-14.json")
        os.makedirs(os.path.dirname(day_file), exist_ok=True)
        with open(day_file, "w", encoding="utf-8") as f:
            json.dump(_DAY, f, ensure_ascii=False)

        conn = mig.get_connection()
        n = mig.migrate_execution_audit(conn)
        conn.commit()
        rows = conn.execute(
            "SELECT date,kind,symbol,action FROM execution_audit ORDER BY kind,symbol"
        ).fetchall()
        assert n == 3, f"应迁移 3 条，实际 {n}"
        kinds = {(r[1], r[2]): r[3] for r in rows}
        assert kinds.get(("buy", "300124")) == "买入", f"actionable buy 错标: {rows}"
        assert ("buy", "600660") in kinds, f"blocked_buys 丢失: {rows}"
        assert kinds.get(("sell", "600001")) == "减仓", f"缺 kind 应 fallback sell: {rows}"
        # 旧错标行必须已不存在（不得有 (sell,300124) 残留）
        assert ("sell", "300124") not in kinds, f"旧错标行残留: {rows}"
        assert len(rows) == 3, f"行数应 3，实际 {len(rows)}"

        # 幂等复跑
        mig.migrate_execution_audit(conn)
        conn.commit()
        again = conn.execute("SELECT COUNT(*) FROM execution_audit").fetchone()[0]
        assert again == 3, f"复跑后应仍 3 行，实际 {again}"
        conn.close()

        # ---- trade_intents 孤儿对账 ----
        conn = mig.get_connection()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trade_intents (
                id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, symbol TEXT NOT NULL,
                name TEXT, action TEXT, reason TEXT, price REAL, bucket TEXT, strategy TEXT,
                atr REAL, atr_stop REAL, fib_tp TEXT, created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, symbol, action))
        """)
        # 预埋孤儿（磁盘无此文件日期）+ 一条真行
        conn.executemany(
            "INSERT INTO trade_intents (date,symbol,name,action,created_at,status) VALUES (?,?,?,?,?,?)",
            [("2026-11-06", "600160", "巨化股份", "卖出", "2026-11-06T15:40:41", "PENDING"),
             ("2026-12-14", "300124", "汇川技术", "买入", "2026-12-14T15:40:41", "FILLED")],
        )
        conn.commit()
        ti_file = os.path.join(tmp, "data", "trade_intents", "2026-12-14_intents.json")
        os.makedirs(os.path.dirname(ti_file), exist_ok=True)
        with open(ti_file, "w", encoding="utf-8") as f:
            json.dump({"300124": {"name": "汇川技术", "action": "买入", "status": "FILLED",
                                  "created_at": "2026-12-14T15:40:41"}}, f, ensure_ascii=False)
        mig.migrate_trade_intents(conn)
        conn.commit()
        ti_rows = conn.execute("SELECT date,symbol,action,status FROM trade_intents").fetchall()
        assert len(ti_rows) == 1, f"孤儿应被清理只剩 1 行，实际 {ti_rows}"
        assert ti_rows[0][0] == "2026-12-14" and ti_rows[0][1] == "300124"
        mig.migrate_trade_intents(conn)
        assert conn.execute("SELECT COUNT(*) FROM trade_intents").fetchone()[0] == 1
        conn.close()
        print("SELFTEST PASSED: execution_audit kind 按源落库 / 旧错标清理 / 幂等 / "
              "trade_intents 孤儿清理")
    finally:
        mig.WORKSPACE, mig.DB_PATH = orig_ws, orig_db


if __name__ == "__main__":
    main()
