#!/usr/bin/env python3
"""structural_fix_tickets json → sqlite 同步契约测试（2026-12-15）。

背景：error_attribution.build_tickets 产的 SFT-*（unified_v2：created/pattern_class/
strategy/primary_guard/rc_90d）与 logic_audit_guard 产的 AUDIT-*（created_at/
trigger_date/rc_signature/rc_count/affected_tasks）两套 schema 并存，迁移函数只读
AUDIT 字段 → SFT 工单 12 张全撞 NOT NULL；且改 ticket_id 后 sqlite 留孤儿行。

契约：
1. SFT 工单能写入 sqlite（字段兼容映射）
2. AUDIT 工单保持原样映射
3. 孤儿对账：sqlite 有、json 没有的 ticket_id → 被删除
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
from analysis.safe_write import backup_atomic_write

_SCHEMA = """
CREATE TABLE structural_fix_tickets (
    ticket_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    trigger_date TEXT NOT NULL,
    rc_signature TEXT NOT NULL,
    rc_count INTEGER NOT NULL,
    affected_tasks TEXT NOT NULL,
    failure_pattern TEXT, root_cause TEXT, root_cause_detail TEXT,
    fix_action TEXT, fix_detail TEXT, regression_test TEXT, guard_script TEXT,
    pipeline_step TEXT, status TEXT NOT NULL DEFAULT 'OPEN',
    closed_at TEXT, fix_note TEXT, target_close TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""

_SFT = {
    "ticket_id": "SFT-20261215-001", "created": "2026-12-15T16:15:20",
    "pattern_class": "tier_gate", "strategy": "ema_obv", "primary_guard": "tier",
    "rc_90d": 96, "last_seen": "2026-12-15T15:46:08", "evidence": [],
    "status": "OPEN", "fix_note": "",
}
_AUDIT = {
    "ticket_id": "AUDIT-20261205-x", "trigger_date": "2026-12-05",
    "rc_signature": "ops.x", "rc_count": 3, "affected_tasks": ["a", "b"],
    "failure_pattern": "x", "status": "OPEN", "created_at": "2026-12-05T06:00:00",
}


def main():
    tmp = tempfile.mkdtemp(prefix="tixsync_")
    orig_ws, orig_db = mig.WORKSPACE, mig.DB_PATH
    try:
        mig.WORKSPACE = tmp
        mig.DB_PATH = os.path.join(tmp, "analytics.db")
        c = sqlite3.connect(mig.DB_PATH)
        c.execute(_SCHEMA)
        c.commit(); c.close()

        tickets_file = os.path.join(tmp, "data", "failure_cases", "structural_fix_tickets.json")
        os.makedirs(os.path.dirname(tickets_file), exist_ok=True)

        def _write(tickets):
            backup_atomic_write(tickets_file, {'tickets': tickets}, ensure_ascii=False)

        # 1) SFT + AUDIT 都能写入
        _write([_SFT, _AUDIT])
        conn = mig.get_connection()
        n = mig.migrate_structural_fix_tickets(conn)
        conn.close()
        assert n == 2, f"应迁移 2 条，实际 {n}"
        c = sqlite3.connect(mig.DB_PATH)
        rows = {r[0]: r for r in c.execute(
            "SELECT ticket_id, created_at, trigger_date, rc_signature, rc_count FROM structural_fix_tickets")}
        assert rows["SFT-20261215-001"][1] == "2026-12-15T16:15:20"
        assert rows["SFT-20261215-001"][2] == "2026-12-15"          # trigger_date 从 created 派生
        assert rows["SFT-20261215-001"][3] == "tier_gate/ema_obv/tier"
        assert rows["SFT-20261215-001"][4] == 96                     # rc_count ← rc_90d
        assert rows["AUDIT-20261205-x"][3] == "ops.x"
        assert rows["AUDIT-20261205-x"][4] == 3
        c.close()

        # 2) 孤儿对账：json 里只剩 SFT → AUDIT 行应被删
        _write([_SFT])
        conn = mig.get_connection()
        mig.migrate_structural_fix_tickets(conn)
        conn.close()
        c = sqlite3.connect(mig.DB_PATH)
        ids = [r[0] for r in c.execute("SELECT ticket_id FROM structural_fix_tickets")]
        assert ids == ["SFT-20261215-001"], f"孤儿未清理: {ids}"
        c.close()

        # 3) 复跑幂等
        conn = mig.get_connection()
        mig.migrate_structural_fix_tickets(conn)
        conn.close()
        c = sqlite3.connect(mig.DB_PATH)
        assert c.execute("SELECT COUNT(*) FROM structural_fix_tickets").fetchone()[0] == 1
        c.close()

        print("SELFTEST PASSED: SFT/AUDIT 双 schema 兼容 / 孤儿对账 / 幂等 均通过")
    finally:
        mig.WORKSPACE, mig.DB_PATH = orig_ws, orig_db


if __name__ == "__main__":
    main()
