#!/usr/bin/env python3
"""ledger_dedup_guard.py — 失败案例台账重复落盘门禁

背景 / 为什么存在
----------------
2026-12-18 深究守卫有效性审计时发现：EA 侧 13 张 OPEN 工单里有 6 张是**误开票**，
根因是 `data/failure_cases/ledger.jsonl` **重复落盘** → RC（90 天窗口复发计数）被放大
3~5 倍 → 本应 RC<3 的签名被误判为 RC≥3 而自动开票。

实测证据（修复前）：
  - 台账 blocked_signal 条目 247 条，唯一语义组合仅 165 条（重复 82 条）
  - 重复次数分布 {×1:127, ×2:12, ×3:9, ×4:16, ×5:1}
  - 重复是**跨轮次**的（时间戳如 04:53 / 04:57 / 15:01 / 15:15 / 15:30），
    即同一天内多轮 cron 各自把同一批信号重新追加了一遍
  - 根因：`analysis/error_attribution.py` 的台账幂等 key **包含 timestamp**，
    多轮 cron 重跑时 timestamp 不同 → 幂等形同虚设

修复（2026-12-18）：
  - 写入侧：幂等 key 改为**语义键**（不含 timestamp），SSOT = `analysis/error_attribution.py::case_semantic_key`
  - 聚合侧：`build_tickets()` 按同一语义键去重后再 `rc += 1`
  - 本门禁：持续盯台账，发现新增重复立即报红（防止修复被回退）

与既有门禁的职责边界（避免并行造第二份同职工具）
--------------------------------------------------
  - `scripts/ledger_volume_guard.py`  → 查「台账**有没有长新数据**」（断供/回滚/假成功）
  - 本门禁                            → 查「台账**有没有重复落盘**」（污染 RC 计数）
  - 两者互补，不重叠。

退出码
------
  0 = 通过（无新增重复 / 仅存量已登记基线）
  1 = 违规（发现基线外的新增重复落盘）

用法
----
    python3 scripts/ledger_dedup_guard.py              # 检查
    python3 scripts/ledger_dedup_guard.py --selftest   # 对抗性自测
    python3 scripts/ledger_dedup_guard.py --report     # 输出明细（供人工核查）

设计原则
--------
1. **棘轮基线**：存量重复（修复前已落盘的 82 条）冻结进基线文件，不阻断；
   只对**基线外新增**重复报红 → 避免一次性误伤，同时防止修复被回退。
2. 语义键与生产代码共用（`case_semantic_key`），禁止门禁自造第二份口径。
3. 异常必须可见（禁静默），坏行跳过但计数上报。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

WS = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WS, os.path.join(WS, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.error_attribution import case_semantic_key  # noqa: E402

LEDGER = os.path.join(WS, "data", "failure_cases", "ledger.jsonl")
BASELINE = os.path.join(WS, "data", "ledger_dedup_baseline.json")

# 基线只冻结「重复组合的键集合」，不冻结条数：
# 同一组合若再追加一条 → 新增重复 → 报红；存量组合不再追加 → 不报红。
BASE_KEYS_ENV = "LEDGER_DEDUP_BASELINE_KEYS"


def load_ledger(path=LEDGER):
    """返回 (rows, bad_lines)。坏行跳过但计数上报（禁静默）。"""
    rows = []
    bad = 0
    if not os.path.exists(path):
        return rows, bad
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if not isinstance(e, dict):
                bad += 1
                continue
            if e.get("type") != "blocked_signal":
                continue
            rows.append(e)
    return rows, bad


def duplicate_report(rows):
    """返回 (重复组 dict, 重复总条数)。组: semantic_key → [row, ...]"""
    groups = {}
    for r in rows:
        groups.setdefault(case_semantic_key(r), []).append(r)
    dups = {k: v for k, v in groups.items() if len(v) > 1}
    extra = sum(len(v) - 1 for v in dups.values())
    return dups, extra


def _key_to_str(k):
    """语义键（元组）→ 可 JSON 序列化的稳定字符串。"""
    return json.dumps(list(k), ensure_ascii=False)


def _str_to_key(s):
    """基线字符串 → 语义键（元组）。元素可能是 str 或 list（守卫组）。"""
    try:
        parts = json.loads(s)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(parts, list) or len(parts) != 5:
        return None
    guards = parts[4]
    if isinstance(guards, list):
        guards = tuple(guards)
    return (parts[0], parts[1], parts[2], parts[3], guards)


def load_baseline():
    if not os.path.exists(BASELINE):
        return set()
    try:
        with open(BASELINE, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"⚠️ 基线文件读取失败（本次按空基线处理）: {e}", file=sys.stderr)
        return set()
    keys = raw.get("duplicate_keys") if isinstance(raw, dict) else None
    out = set()
    for s in (keys or []):
        k = _str_to_key(s)
        if k is None:
            print(f"⚠️ 基线条目解析失败（已跳过）: {s}", file=sys.stderr)
            continue
        out.add(k)
    return out


def save_baseline(dups, path=BASELINE):
    """冻结当前重复组合为基线（原子写 + .bak 备份保护）。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "存量重复落盘基线（修复前历史数据）。基线外新增重复 → exit 1。",
        "duplicate_count": len(dups),
        "duplicate_keys": sorted(_key_to_str(k) for k in dups.keys()),
    }
    # 写前 .bak 备份（重写型铁律：备份失败 → 拒绝写盘）
    if os.path.exists(path):
        try:
            shutil.copy2(path, path + ".bak")
        except Exception as e:  # noqa: BLE001
            print(f"❌ 基线备份失败，拒绝写盘: {e}")
            raise
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def check(rows, baseline_keys, report=False):
    dups, extra = duplicate_report(rows)
    new_dups = {k: v for k, v in dups.items() if k not in baseline_keys}
    new_extra = sum(len(v) - 1 for v in new_dups.values())
    if report and new_dups:
        print("── 基线外新增重复组明细 ──")
        for k, v in sorted(new_dups.items(), key=lambda x: -len(x[1])):
            ts = [str(r.get("timestamp"))[:19] for r in v]
            print(f"  {k}  ×{len(v)}  ts={ts}")
    return dups, extra, new_dups, new_extra


def selftest():
    """对抗性自测：语义键去重行为必须正确。"""
    cases = []

    def ok(name, cond):
        cases.append((name, bool(cond)))

    base = {
        "date": "2026-12-18", "symbol": "300014", "strategy": "ema_obv",
        "raw_action": "卖出", "blocked_by": {"tier": "BLOCK(...)"},
        "timestamp": "2026-12-18T04:53:25.414201",
    }
    # 1. 同日同票同守卫、不同 timestamp → 应视为同一语义键
    a = dict(base)
    b = dict(base, timestamp="2026-12-18T15:01:13.623840")
    ok("同语义键(timestamp 不同) → key 相同",
       case_semantic_key(a) == case_semantic_key(b))
    # 2. 不同日 → key 不同
    c = dict(base, date="2026-12-17")
    ok("跨交易日 → key 不同", case_semantic_key(a) != case_semantic_key(c))
    # 3. 不同票 → key 不同
    d = dict(base, symbol="600160")
    ok("不同标的 → key 不同", case_semantic_key(a) != case_semantic_key(d))
    # 4. 不同守卫组 → key 不同
    e = dict(base, blocked_by={"stale_data": "BLOCK(...)"})
    ok("不同守卫组 → key 不同", case_semantic_key(a) != case_semantic_key(e))
    # 5. 守卫组顺序不同 → key 相同（sorted 保证）
    f = dict(base, blocked_by={"tier": "BLOCK(...)", "dedup": "BLOCK(exec)"})
    g = dict(base, blocked_by={"dedup": "BLOCK(exec)", "tier": "BLOCK(...)"})
    ok("守卫组顺序不同 → key 相同", case_semantic_key(f) == case_semantic_key(g))
    # 6. 不同策略 → key 不同
    h = dict(base, strategy="kdj_cci")
    ok("不同策略 → key 不同", case_semantic_key(a) != case_semantic_key(h))
    # 7. 不同动作 → key 不同
    i = dict(base, raw_action="买入")
    ok("不同动作 → key 不同", case_semantic_key(a) != case_semantic_key(i))

    # 8. duplicate_report 检出重复
    rows = [a, b, c]
    dups, extra = duplicate_report(rows)
    ok("duplicate_report 检出 1 组重复 / extra=1",
       len(dups) == 1 and extra == 1)
    # 9. 无重复时 extra=0
    dups2, extra2 = duplicate_report([a, c, d])
    ok("无重复 → extra=0", extra2 == 0 and len(dups2) == 0)
    # 10. check() 基线抑制：已登记基线内重复不报红
    base_keys = set(dups.keys())
    _, _, new_dups, new_extra = check(rows, base_keys)
    ok("基线内重复 → 不报红", len(new_dups) == 0 and new_extra == 0)
    # 10b. 基线序列化/反序列化往返一致（元组 ↔ 字符串）
    rt = _str_to_key(_key_to_str(next(iter(dups.keys()))))
    ok("基线 key 序列化往返一致", rt == next(iter(dups.keys())))
    # 10c. 坏基线条目安全跳过
    ok("坏基线条目 → None（不抛异常）", _str_to_key("not-json") is None)
    # 11. check() 基线外新增重复 → 报红
    other = dict(base, symbol="000987")
    other2 = dict(other, timestamp="2026-12-18T15:30:00.000000")
    _, _, new_dups2, new_extra2 = check(rows + [other, other2], base_keys)
    ok("基线外新增重复 → 报红", len(new_dups2) == 1 and new_extra2 == 1)
    # 12. 空台账不崩
    dups3, extra3 = duplicate_report([])
    ok("空台账 → extra=0", extra3 == 0)

    passed = sum(1 for _, c in cases if c)
    failed = len(cases) - passed
    for name, c in cases:
        print(f"  {'✅' if c else '❌'} {name}")
    print(f"\n自测: {passed}/{len(cases)} 通过" + ("" if failed == 0 else f"，{failed} 失败"))
    return 0 if failed == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true", help="对抗性自测")
    ap.add_argument("--report", action="store_true", help="输出明细")
    ap.add_argument("--freeze-baseline", action="store_true",
                    help="把当前重复组合冻结进基线（存量豁免）")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    rows, bad = load_ledger()
    if not os.path.exists(LEDGER):
        print(f"⚠️ 台账不存在: {LEDGER}（按空处理）")

    dups, extra = duplicate_report(rows)
    if args.freeze_baseline:
        save_baseline(dups)
        print(f"✅ 已冻结基线: {len(dups)} 组重复 / {extra} 条冗余 → {BASELINE}")
        return 0

    baseline_keys = load_baseline()
    _, _, new_dups, new_extra = check(rows, baseline_keys, report=args.report)

    total_groups = len(dups)
    print(f"📊 台账 blocked_signal: {len(rows)} 条，语义唯一组合 {len(rows) - extra} 条")
    print(f"   重复组 {total_groups}（冗余 {extra} 条）| 基线已登记 {len(baseline_keys)} 组")
    if bad:
        print(f"⚠️ 坏行 {bad} 条已跳过（不计入统计）")
    if new_dups:
        print(f"❌ 基线外新增重复落盘: {len(new_dups)} 组 / {new_extra} 条冗余")
        print(f"   → 台账幂等可能被回退（语义键应不含 timestamp）；请核对 analysis/error_attribution.py")
        return 1
    print("✅ 台账无基线外重复落盘（RC 计数未被污染）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
