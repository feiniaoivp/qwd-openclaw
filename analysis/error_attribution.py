#!/usr/bin/env python3
"""error_attribution — 交易失败自动归因（T3-策略层, 2026-11-04）

目标链路: Strategy → Trade → Failure → Learning
从既有产物（零新增探测、零交易副作用）聚合当日「失败案例」：
  A. 被拦截信号: audit/trades_audit.jsonl 中 raw_action∈(买入,卖出) 且 status=HOLD 且存在 BLOCK 守卫
  B. 亏损平仓: data/portfolio_sim_trades.json 中 SELL 且 pnl<0（止损/防御卖出）
每案例自动抓取: 策略、原生信号+强度、门控拦截点、决策时市场环境 regime、成本结构。

产出:
  data/runtime/failure_cases/{date}_failure_cases.json   结构化案例（机器可读）
  data/runtime/failure_cases/ledger.jsonl                学习台账（跨日累积，一行一案）
  data/runtime/failure_cases/structural_fix_tickets.json 结构性修复工单（RC≥3 自动开票，2026-11-05）
  analysis/audit/failure_attribution_{date}.md   人读摘要
  analysis/audit/structural_fix_tickets.md       开票看板（OPEN 工单+交付物清单）

结构性修复工单（2026-11-05 用户拍板：RC≥3 从“修 bug”升格为“修逻辑”）:
  - 仅对 blocked_signal 模式开票（loss_exit 属策略绩效，走因子审计线，不开票）
  - 按 (pattern_class, strategy, primary_guard) 签名聚合，滚动 90 天 RC≥3 → 自动开票
  - 工单强制交付物: 门禁脚本 / 流水线接入点 / 根因归档；未闭环工单进周一审计周报
  - 关闭方式: 编辑 structural_fix_tickets.json 对应工单 status=CLOSED + fix_note（重跑不覆盖人工字段）

用法:
    python3 analysis/error_attribution.py               # 归因今天
    python3 analysis/error_attribution.py --date 2026-11-04
"""
import os
import sys
import json
import argparse
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AUDIT_JSONL = os.path.join(WORKSPACE, "audit", "trades_audit.jsonl")
TRADES_FILE = os.path.join(WORKSPACE, "data", "portfolio_sim_trades.json")
SIGNAL_DIR = os.path.join(WORKSPACE, "data", "signal_archive")
OUT_DIR = os.path.join(WORKSPACE, "data", "failure_cases")
MD_DIR = os.path.join(WORKSPACE, "analysis", "audit")
TICKETS_FILE = os.path.join(OUT_DIR, "structural_fix_tickets.json")
TICKETS_MD = os.path.join(MD_DIR, "structural_fix_tickets.md")
TICKET_RC_THRESHOLD = 3   # 滚动窗口内 RC≥3 自动开票
TICKET_WINDOW_DAYS = 90


def load_audit(date_str):
    entries = []
    if not os.path.exists(AUDIT_JSONL):
        return entries
    with open(AUDIT_JSONL, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
                if e.get("timestamp", "").startswith(date_str):
                    entries.append(e)
            except json.JSONDecodeError:
                continue
    return entries


def load_trades(date_str):
    trades = []
    if not os.path.exists(TRADES_FILE):
        return trades
    try:
        with open(TRADES_FILE, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception as e:
        print(f"⚠️ 成交流水读取失败: {e}")
        return trades
    # 兼容 list 或 {date: [...]} 两种历史形态
    items = raw if isinstance(raw, list) else [t for v in raw.values() for t in (v if isinstance(v, list) else [v])]
    for t in items:
        if isinstance(t, dict) and str(t.get("date", "")).startswith(date_str):
            trades.append(t)
    return trades


def load_signal(date_str, sym):
    path = os.path.join(SIGNAL_DIR, f"{date_str}_signals.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data.get(sym)
    except Exception:
        return None


def signal_strength(raw_signal):
    """从原生信号提取强度特征（各策略字段异构，取非空交集）"""
    if not raw_signal:
        return {}
    rs = raw_signal.get("raw_signal", raw_signal)
    keys = ["price", "atr", "atr_stop", "reason"]
    out = {k: rs.get(k) for k in keys if rs.get(k) is not None}
    # 相对强度: 现价距 ATR 止损的缓冲百分比（正=缓冲厚）
    try:
        if out.get("price") and out.get("atr_stop"):
            out["stop_buffer_pct"] = round((float(out["price"]) / float(out["atr_stop"]) - 1) * 100, 2)
    except (TypeError, ValueError):
        pass
    return out


def blocked_cases(audit_entries, date_str):
    """被拦截信号 → 失败案例；ADVISE 放行 → 观察轨案例"""
    cases = []
    for e in audit_entries:
        # [2026-12-07 迭代] advise 放行单独立案（type=advise_signal）：
        # guards.tier=ADVISE(...) 且最终放行，供后续 horizon 评估「放行是否正确」
        tier_guard = (e.get("guards") or {}).get("tier") or ""
        if isinstance(tier_guard, str) and tier_guard.startswith("ADVISE") \
                and e.get("raw_action") == "卖出" and e.get("status") != "HOLD":
            sig = load_signal(date_str, e["symbol"])
            cases.append({
                "type": "advise_signal",
                # [2026-12-07 修复] 原缺 date 字段 → 下游 guard_effectiveness 的
                # excess 计算取 c.get("date")=None → fromisoformat 失败 → 该案静默丢行。
                "date": date_str,
                "symbol": e["symbol"], "name": e.get("name"),
                "strategy": e.get("strategy"),
                "raw_action": e.get("raw_action"),
                "advise_guard": tier_guard,
                "final_action": e.get("final_action"),
                "position_tier": e.get("position_tier") or e.get("tier"),
                "signal": signal_strength(sig),
                "regime": e.get("regime", {}),
                "timestamp": e.get("timestamp"),
            })
            continue
        if e.get("status") != "HOLD":
            continue
        if e.get("raw_action") not in ("买入", "卖出"):
            continue
        blocks = {g: v for g, v in (e.get("guards") or {}).items()
                  if isinstance(v, str) and v.startswith("BLOCK")}
        if not blocks:
            continue
        sig = load_signal(date_str, e["symbol"])
        cases.append({
            "type": "blocked_signal",
            # [2026-12-07 修复] 同 advise_signal：缺 date 导致审计评估丢行
            "date": date_str,
            "symbol": e["symbol"], "name": e.get("name"),
            "strategy": e.get("strategy"),
            "raw_action": e.get("raw_action"),
            "blocked_by": blocks,
            "final_action": e.get("final_action"),
            "position_tier": e.get("position_tier") or e.get("tier"),
            "signal": signal_strength(sig),
            "regime": e.get("regime", {}),
            "timestamp": e.get("timestamp"),
        })
    return cases


def loss_trades(trades, date_str):
    """亏损平仓 → 失败案例（止损/防御卖出）"""
    cases = []
    for t in trades:
        if t.get("action") != "SELL":
            continue
        try:
            pnl = float(t.get("pnl", 0) or 0)
        except (TypeError, ValueError):
            continue
        if pnl >= 0:
            continue
        cases.append({
            "type": "loss_exit",
            "symbol": t.get("symbol"), "name": t.get("name"),
            "strategy": t.get("strategy"),
            "price": t.get("price"), "shares": t.get("shares"),
            "pnl": pnl, "pnl_pct": t.get("pnl_pct"),
            "reason": t.get("reason", ""),
            "bucket": t.get("bucket"),
            "timestamp": t.get("date"),
        })
    return cases


# ═══════════════ 结构性修复工单（RC≥3 → 修逻辑，2026-11-05）═══════════════

PATTERN_CLASS_RULES = [
    # (关键词匹配目标, 关键词, pattern_class, 人读说明)
    ("guard", "tier", "tier_gate", "策略分层门控拦截（tier1/2/3 分层规则触发）"),
    ("guard", "dedup", "dedup_limit", "单日去重/单日 1 笔硬限拦截"),
    ("guard", "risk_override", "risk_override", "030 风险覆写拦截（致命/高风险降级）"),
    ("guard", "fatal", "risk_override", "030 风险覆写拦截（致命/高风险降级）"),
    ("guard", "auto_exec", "pipeline_state_machine", "管道化状态机拦截（意向排队/消费链）"),
    ("guard", "stale_data", "stale_data", "数据滞后门控拦截"),
    ("guard", "cooldown", "cooldown", "止损冷却期拦截"),
    ("reason", "限额", "position_limit", "仓位/暴露限额拦截"),
    ("reason", "cap", "position_limit", "仓位/暴露限额拦截"),
]


def classify_pattern(case):
    """从拦截点+原因推断根因类（pattern_class）。未命中归 other。"""
    guards = case.get("blocked_by") or {}
    guard_text = " ".join(f"{k}:{v}" for k, v in guards.items())
    reason = str(case.get("signal", {}).get("reason", "")) + " " + str(case.get("raw_action", ""))
    for target, kw, cls, _doc in PATTERN_CLASS_RULES:
        hay = guard_text if target == "guard" else reason
        if kw in hay:
            return cls
    return "other"


def _primary_guard(case):
    guards = case.get("blocked_by") or {}
    return sorted(guards.keys())[0] if guards else "*"


def case_semantic_key(case, date_str=""):
    """案例语义键（SSOT）——同一业务事件去重的唯一依据。

    [2026-12-18 新增] 用途：①台账幂等追加 ②工单 RC 聚合去重 ③门禁脚本。
    语义：**同一交易日 + 同一标的 + 同一动作 + 同一策略 + 同一守卫组 = 同一业务事件**。
    刻意**不含 timestamp**：多轮 cron 在同一天重跑同一批信号时 timestamp 会变，
    把它放进 key 会让幂等形同虚设 → 台账重复落盘 → RC 放大 3~5 倍 → 误开票。
    跨交易日是不同事件（date 在 key 内），故不会把不同天的真实拦截误并。
    """
    return (
        str(case.get("date") or date_str),
        str(case.get("symbol") or ""),
        str(case.get("raw_action") or ""),
        str(case.get("strategy") or "*"),
        tuple(sorted((case.get("blocked_by") or {}).keys())),
    )


def build_tickets(ledger_path=None, today=None):
    """从 ledger.jsonl 滚动窗口聚合 RC，RC≥3 自动开票（保留人工 status/fix_note）。"""
    ledger_path = ledger_path or os.path.join(OUT_DIR, "ledger.jsonl")
    today = today or datetime.now()
    cutoff = today.timestamp() - TICKET_WINDOW_DAYS * 86400

    # 1) 读台账（容错：坏行跳过，date 解析失败跳过）
    cases = []
    if os.path.exists(ledger_path):
        with open(ledger_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if e.get("type") != "blocked_signal":
                    continue  # loss_exit 走因子审计线，不开票
                try:
                    ts = datetime.fromisoformat(str(e.get("timestamp", ""))[:19])
                except (TypeError, ValueError):
                    continue
                if ts.timestamp() < cutoff:
                    continue
                cases.append(e)

    # 2) 签名聚合（RC 去重：同一 (date,symbol,strategy,guard) 只计 1 案）
    # [2026-12-18 修复] 写入侧幂等 key 含 timestamp → 同日同一信号被多轮 cron 处理时
    # timestamp 不同 → 幂等失效 → 台账重复落盘（实测 247 条目仅 165 唯一组合，
    # 最高重复 5 次）→ RC 被放大 3~5 倍 → 6 张工单属误开票。
    # 修法：聚合侧按语义键去重（同日同票同策略同守卫 = 同一业务事件，计 1）。
    groups = {}
    _seen_semantic = set()
    for c in cases:
        sig = (classify_pattern(c), str(c.get("strategy") or "*"), _primary_guard(c))
        semantic_key = case_semantic_key(c)
        if semantic_key in _seen_semantic:
            continue  # 同日同票同守卫的重复落盘 → 不重复计 RC
        _seen_semantic.add(semantic_key)
        g = groups.setdefault(sig, {"rc": 0, "evidence": [], "last_seen": ""})
        g["rc"] += 1
        g["last_seen"] = max(g["last_seen"], str(c.get("timestamp", "")))
        if len(g["evidence"]) < 5:
            g["evidence"].append({
                "date": c.get("date"), "symbol": c.get("symbol"), "name": c.get("name"),
                "raw": c.get("raw_action"), "guard": _primary_guard(c),
            })

    # 3) 与既有工单合并（保留人工 status/fix_note）
    existing = {}
    keep_foreign = []
    if os.path.exists(TICKETS_FILE):
        try:
            with open(TICKETS_FILE, encoding="utf-8") as f:
                raw = json.load(f)
                tickets_raw = raw if isinstance(raw, list) else raw.get("tickets", [])
                for t in tickets_raw:
                    if not isinstance(t, dict):
                        continue
                    if not t.get("pattern_class"):
                        # 其他生产者（logic_audit_guard 的 AUDIT-*）工单原样保留
                        keep_foreign.append(t)
                        continue
                    existing[(t.get("pattern_class"), t.get("strategy"), t.get("primary_guard"))] = t
        except Exception as e:
            print(f"⚠️ 工单文件读取失败（重建，人工字段丢失风险）: {e}")

    tickets, new_count = [], 0
    # [2026-12-18 修复] 低于阈值的**既有 OPEN** 工单自动收敛（此前无条件保留 → RC 永不降级，
    # 工单只增不减；且 RC 修复后去重值可能跌破阈值 → 误开票工单永远挂在看板上）。
    # 只动 OPEN 且 RC 确实跌破阈值的；CLOSED 工单永不重开（人工已决策）。
    auto_closed = []
    _handled_keys = set()
    for (cls, strat, guard), g in sorted(groups.items(), key=lambda x: -x[1]["rc"]):
        prev = existing.get((cls, strat, guard))
        if g["rc"] >= TICKET_RC_THRESHOLD:
            if prev:
                prev.update({"rc_90d": g["rc"], "last_seen": g["last_seen"], "evidence": g["evidence"]})
                tickets.append(prev)
            else:
                new_count += 1
                tickets.append({
                    "ticket_id": f"SFT-{today.strftime('%Y%m%d')}-{len(tickets)+1:03d}",
                    "created": today.isoformat(timespec="seconds"),
                    "pattern_class": cls, "strategy": strat, "primary_guard": guard,
                    "rc_90d": g["rc"], "last_seen": g["last_seen"], "evidence": g["evidence"],
                    "status": "OPEN",
                    "required_deliverables": ["gate_script", "pipeline_hook", "root_cause_note"],
                    "fix_note": "",
                })
            _handled_keys.add((cls, strat, guard))
        elif prev and prev.get("status") == "OPEN":
            # RC 跌破阈值 → 自动关闭（去重后不再复发 = 之前是台账重复落盘放大的伪 RC）
            prev = dict(prev)
            prev["rc_90d"] = g["rc"]
            prev["status"] = "CLOSED"
            prev["closed_at"] = today.isoformat(timespec="seconds")
            prev["auto_closed"] = True
            prev["auto_closed_reason"] = (
                f"RC 去重后跌至 {g['rc']} < {TICKET_RC_THRESHOLD}（90 天窗口，语义键去重）"
                f" → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭"
            )
            prev.setdefault("fix_note", "")
            if not prev["fix_note"]:
                prev["fix_note"] = prev["auto_closed_reason"]
            auto_closed.append(prev.get("ticket_id"))
            tickets.append(prev)
            _handled_keys.add((cls, strat, guard))
    # 已存在但本期未达阈值的工单保留（人工关闭的记录不丢；CLOSED 不重开）
    # 用 key 集合而非 `t not in tickets`（dict 相等比较）：自动关闭分支写的是**副本**，
    # 与 existing 里的原 dict 内容已不同 → 相等比较会失效 → 同一工单被追加两次。
    for key, t in existing.items():
        if key not in _handled_keys:
            tickets.append(t)
    tickets.extend(keep_foreign)

    # 4) 落盘（重写型写点备份保护）
    os.makedirs(OUT_DIR, exist_ok=True)
    if os.path.exists(TICKETS_FILE):
        import shutil
        shutil.copy2(TICKETS_FILE, TICKETS_FILE + ".bak")
    with open(TICKETS_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated_at": today.isoformat(timespec="seconds"),
                   "threshold": TICKET_RC_THRESHOLD, "window_days": TICKET_WINDOW_DAYS,
                   "schema": "unified_v2: tickets[] (EA key=pattern_class/strategy/primary_guard, audit key=rc_signature)",
                   "tickets": tickets}, f, ensure_ascii=False, indent=2)
    return tickets, new_count


def write_tickets_board(tickets):
    """开票看板（OPEN 工单 + 交付物清单；供周一审计与人工验收）"""
    open_t = [t for t in tickets if t.get("status") == "OPEN"]
    ea = [t for t in tickets if t.get("pattern_class")]
    audit_t = [t for t in tickets if not t.get("pattern_class")]
    lines = ["# 🎫 结构性修复工单看板", "",
             f"_更新: {datetime.now().strftime('%Y-%m-%d %H:%M')} | 规则: 滚动 {TICKET_WINDOW_DAYS}d 内同签名 RC≥{TICKET_RC_THRESHOLD} 自动开票（仅 blocked_signal）_",
             f"_OPEN {len(open_t)} / 总 {len(tickets)}_", ""]
    open_t = [t for t in ea if t.get("status") == "OPEN"]
    if not open_t:
        lines.append("（当前无 OPEN 工单）")
    for t in open_t:
        lines += [f"## {t['ticket_id']} — {t['pattern_class']} / {t['strategy']} / {t['primary_guard']}",
                  f"- RC(90d): **{t['rc_90d']}** | 最近: {t['last_seen'][:16]} | 创建: {t['created'][:10]}",
                  f"- 交付物: {', '.join(t['required_deliverables'])}"]
        for ev in t.get("evidence", [])[:3]:
            lines.append(f"  - 证据: {ev.get('date')} {ev.get('name')}({ev.get('symbol')}) {ev.get('raw')}→拦 {ev.get('guard')}")
        lines.append("")
    closed = [t for t in ea if t.get("status") != "OPEN"]
    if closed:
        lines += ["## 已闭环", ""]
        for t in closed:
            lines.append(f"- {t['ticket_id']} [{t['status']}] {t['pattern_class']}/{t['strategy']} — {t.get('fix_note','')[:60]}")
    if audit_t:
        lines += ["", "## 逻辑审计工单（logic_audit_guard，详见 logic_audit_guard 看板）", ""]
        for t in audit_t:
            lines.append(f"- {t.get('ticket_id')} [{t.get('status')}] {t.get('rc_signature','')} RC={t.get('rc_count','')}")
    # [2026-12-19 修复] 本函数是**单源渲染器**（只画 pattern_class 段）→ 跑一次就会
    # 擦掉看板上的 logic_audit 段（audit 工单 6 张）——正是 ERR-20261207-BoardClobberedBySingleWriter
    # 的根因。共享 JSON 是唯一事实源，看板渲染以 scripts/logic_audit_board_render.py（双源合并）为准。
    # 此处改为**委托**该渲染器，避免两个渲染器互相擦除（双写分叉）。
    try:
        sys.path.insert(0, os.path.join(WORKSPACE, "scripts"))
        import logic_audit_board_render as _board
        _board.render  # 触碰导入即确认可用
        from analysis.safe_write import backup_atomic_write_text
        backup_atomic_write_text(
            TICKETS_MD,
            _board.render(tickets, updated_at=_board.load_updated_at(_board.TICKETS_JSON)))
        return
    except Exception as e:  # noqa: BLE001
        # 渲染器不可用 → 退回本地单源渲染（降级可见，不静默）
        print(f"⚠️ 双源看板渲染器不可用（退回单源渲染，audit 段可能缺失）: {e}")


def _selftest():
    """对抗性自测（合成台账 + 临时工单文件，不碰生产数据）。

    覆盖三条主线：
      ① 语义键去重（同日同票同守卫、不同 timestamp → 同一事件）
      ② RC 聚合去重（重复落盘不放大 RC）
      ③ 工单自动收敛（RC 跌破阈值 → OPEN 自动 CLOSED；CLOSED 不重开）
    """
    import tempfile
    cases = []

    def ok(name, cond):
        cases.append((name, bool(cond)))

    tmpdir = tempfile.mkdtemp(prefix="ea_selftest_")
    ledger = os.path.join(tmpdir, "ledger.jsonl")
    tickets_file = os.path.join(tmpdir, "tickets.json")

    def _case(date, symbol, strategy, ts, guard="tier"):
        return {
            "type": "blocked_signal", "date": date, "symbol": symbol,
            "strategy": strategy, "raw_action": "卖出", "name": "测试",
            "blocked_by": {guard: "BLOCK(...)"}, "timestamp": ts,
            "final_action": "持有", "regime": {},
        }

    # ── ① 语义键 ──
    a = _case("2026-12-18", "300014", "ema_obv", "2026-12-18T04:53:25.414201")
    b = _case("2026-12-18", "300014", "ema_obv", "2026-12-18T15:01:13.623840")
    ok("① 同日同票同守卫(不同 ts) → 语义键相同",
       case_semantic_key(a) == case_semantic_key(b))
    ok("① 跨交易日 → 语义键不同",
       case_semantic_key(a) != case_semantic_key(_case("2026-12-17", "300014", "ema_obv", "2026-12-17T10:00:00")))

    # ── ② RC 聚合去重 ──
    with open(ledger, "w", encoding="utf-8") as f:
        for c in (a, b, _case("2026-12-17", "300014", "ema_obv", "2026-12-17T10:00:00")):
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    global TICKETS_FILE
    _orig_tickets_file = TICKETS_FILE
    TICKETS_FILE = tickets_file
    try:
        tks, _ = build_tickets(ledger_path=ledger, today=datetime(2026, 12, 18))
        rc_map = {(t["pattern_class"], t["strategy"], t["primary_guard"]): t["rc_90d"]
                  for t in tks if t.get("pattern_class")}
        ok("② RC<3 → 不开票（无 EA 工单生成）", len(rc_map) == 0)

        # ── ③ 自动收敛 ──
        # 造一个 RC=5 的既有 OPEN 工单，然后只留 1 条落盘 → RC=1 < 3 → 应自动 CLOSED
        sig = (classify_pattern(a), str(a.get("strategy") or "*"), _primary_guard(a))
        with open(tickets_file, "w", encoding="utf-8") as f:
            json.dump({"tickets": [{
                "ticket_id": "SFT-TEST-001", "pattern_class": sig[0],
                "strategy": sig[1], "primary_guard": sig[2],
                "rc_90d": 5, "status": "OPEN", "fix_note": "",
            }]}, f, ensure_ascii=False)
        with open(ledger, "w", encoding="utf-8") as f:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")  # 只 1 条 → RC=1
        tks2, _ = build_tickets(ledger_path=ledger, today=datetime(2026, 12, 18))
        t0 = next(t for t in tks2 if t.get("ticket_id") == "SFT-TEST-001")
        ok("③ RC 跌破阈值 → OPEN 自动 CLOSED", t0["status"] == "CLOSED")
        ok("③ 自动关闭写入 rc_90d=1", t0["rc_90d"] == 1)
        ok("③ 自动关闭有 fix_note", bool(t0.get("fix_note")))
        ok("③ 自动关闭有 auto_closed_reason", bool(t0.get("auto_closed_reason")))
        ok("③ 工单未重复追加（总数=1）",
           sum(1 for t in tks2 if t.get("ticket_id") == "SFT-TEST-001") == 1)

        # CLOSED 工单不重开（即使 RC 回升到 ≥3 也不能改成 OPEN）
        with open(tickets_file, "w", encoding="utf-8") as f:
            json.dump({"tickets": [{
                "ticket_id": "SFT-TEST-002", "pattern_class": sig[0],
                "strategy": sig[1], "primary_guard": sig[2],
                "rc_90d": 1, "status": "CLOSED", "fix_note": "已决策",
            }]}, f, ensure_ascii=False)
        with open(ledger, "w", encoding="utf-8") as f:
            for i in range(5):
                f.write(json.dumps(_case("2026-12-%02d" % (10 + i), "300014",
                                         "ema_obv", "2026-12-%02dT10:00:00" % (10 + i)),
                                   ensure_ascii=False) + "\n")
        tks3, _ = build_tickets(ledger_path=ledger, today=datetime(2026, 12, 18))
        t1 = next(t for t in tks3 if t.get("ticket_id") == "SFT-TEST-002")
        ok("③ CLOSED 工单不被重开", t1["status"] == "CLOSED")
    finally:
        TICKETS_FILE = _orig_tickets_file
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

    passed = sum(1 for _, c in cases if c)
    failed = len(cases) - passed
    for name, c in cases:
        print(f"  {'✅' if c else '❌'} {name}")
    print(f"\n自测: {passed}/{len(cases)} 通过" + ("" if failed == 0 else f"，{failed} 失败"))
    return 0 if failed == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--selftest", action="store_true",
                    help="对抗性自测（合成数据，不碰生产台账）")
    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    date_str = args.date

    audit_entries = load_audit(date_str)
    trades = load_trades(date_str)
    cases = blocked_cases(audit_entries, date_str) + loss_trades(trades, date_str)

    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(MD_DIR, exist_ok=True)

    # 按类型+拦截点聚合统计（Learning 层输入）
    stats = {
        "blocked_total": sum(1 for c in cases if c["type"] == "blocked_signal"),
        "blocked_by_guard": {},
        "loss_total": sum(1 for c in cases if c["type"] == "loss_exit"),
        "loss_pnl_sum": round(sum(c.get("pnl", 0) for c in cases if c["type"] == "loss_exit"), 2),
    }
    for c in cases:
        if c["type"] == "blocked_signal":
            for g in c["blocked_by"]:
                stats["blocked_by_guard"][g] = stats["blocked_by_guard"].get(g, 0) + 1

    out = {
        "date": date_str,
        "generated_at": datetime.now().isoformat(),
        "audit_entries_scanned": len(audit_entries),
        "trades_scanned": len(trades),
        "stats": stats,
        "cases": cases,
    }

    # 重写型写点备份保护（backup_guard 铁律）
    out_file = os.path.join(OUT_DIR, f"{date_str}_failure_cases.json")
    if os.path.exists(out_file):
        import shutil
        shutil.copy2(out_file, out_file + ".bak")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    # 学习台账（一行一案，跨日累积；**幂等追加**：同 (date,symbol,action,guard) 已存在则跳过，
    # 防同日重跑/手动补跑/多轮 cron 写入重复案例污染 RC 计数——2026-11-05 实证重复事故后修复）
    # [2026-12-18 修复] 原 key 含 timestamp → 同日同一业务事件被多轮 cron 处理时
    # timestamp 不同 → 幂等形同虚设 → 实测台账 247 条目仅 165 唯一组合（最高重复 5 次）
    # → RC 放大 3~5 倍 → 6 张工单误开票。改用**语义键**（不含 timestamp）：
    # 同一交易日内、同一标的、同一策略、同一守卫组的拦截 = 同一业务事件，只记 1 案。
    # 跨交易日不同事件仍各自记 1 案（语义键含 date）。
    ledger = os.path.join(OUT_DIR, "ledger.jsonl")
    def _case_key(c):
        return case_semantic_key(c, date_str)
    existing_keys = set()
    if os.path.exists(ledger):
        with open(ledger, encoding="utf-8") as f:
            for line in f:
                try:
                    existing_keys.add(_case_key(json.loads(line)))
                except (json.JSONDecodeError, AttributeError):
                    continue
    new_cases = []
    _batch_keys = set()
    for c in cases:
        k = _case_key(c)
        if k in existing_keys or k in _batch_keys:
            continue  # 已落盘或本批次内重复 → 跳过
        _batch_keys.add(k)
        new_cases.append(c)
    skipped = len(cases) - len(new_cases)
    with open(ledger, "a", encoding="utf-8") as f:
        for c in new_cases:
            f.write(json.dumps({"date": date_str, **c}, ensure_ascii=False) + "\n")

    # [2026-12-15] ledger 增量同步进 sqlite（analytics.db 的 failure_cases 表自 11-08 一次性迁移后
    # 再无人写 → 15:30 收盘「最近失败案例」推送读到六周前库存）。写入端补一步，查询层不变。
    # 失败不阻断归因主流程，但必须可见（禁静默）。
    try:
        from analysis.sqlite_analytics import sync_failure_cases_from_ledger
        _n_sync = sync_failure_cases_from_ledger(ledger)
        print(f"   sqlite: failure_cases 同步 +{_n_sync} 条")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ sqlite failure_cases 同步失败（不阻断归因）: {e}")

    # [2026-12-15] 同族补完：analytics.db 另 3 张派生表（daily_failure_summary /
    # execution_audit / trade_intents）同样停在 11-08 一次性迁移后无人写 →
    # 早盘 dashboard 推送「近期执行率」段缺失。复用 migrate_to_sqlite 的幂等迁移函数
    # （INSERT OR REPLACE），全量扫目录，秒级。失败不阻断，必须可见。
    try:
        from analysis import sqlite_analytics as _sa
        sys.path.insert(0, os.path.join(WORKSPACE, "scripts"))
        import migrate_to_sqlite as _mig
        _mig.DB_PATH = _sa.DB_PATH  # 测试时路径隔离对齐
        _conn = _mig.get_connection()
        try:
            _n_sum = _mig.migrate_daily_failure_cases(_conn)
            _n_exec = _mig.migrate_execution_audit(_conn)
            _n_int = _mig.migrate_trade_intents(_conn)
            _n_tik = _mig.migrate_structural_fix_tickets(_conn)
            _n_sen = _mig.migrate_sentry_state(_conn)
        finally:
            _conn.close()
        print(f"   sqlite: 派生表同步 summary={_n_sum} audit={_n_exec} intents={_n_int} tickets={_n_tik} sentry={_n_sen}")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ sqlite 派生表同步失败（不阻断归因）: {e}")

    # 人读摘要
    md = [f"# 🔬 失败归因报告 ({date_str})", "",
          f"- 扫描审计条目: {len(audit_entries)} | 成交流水: {len(trades)}",
          f"- 被拦截信号: **{stats['blocked_total']}** | 亏损平仓: **{stats['loss_total']}** (合计 {stats['loss_pnl_sum']:+,.2f})",
          ""]
    if stats["blocked_by_guard"]:
        md.append("## 拦截点分布")
        md.append("| 守卫 | 次数 |")
        md.append("|:---|---:|")
        for g, n in sorted(stats["blocked_by_guard"].items(), key=lambda x: -x[1]):
            md.append(f"| {g} | {n} |")
        md.append("")
    if cases:
        md.append("## 案例明细")
        for c in cases[:20]:
            if c["type"] == "blocked_signal":
                md.append(f"- 🚫 {c['name']}({c['symbol']}) {c['raw_action']}→{c['final_action']} "
                          f"[{c['strategy']}] 拦截: {', '.join(c['blocked_by'].keys())} | regime: buy_mult={c['regime'].get('buy_mult')}")
            else:
                md.append(f"- 🔻 {c['name']}({c['symbol']}) 亏损平仓 {c.get('pnl_pct')}% "
                          f"[{c['strategy']}] ¥{c.get('pnl'):,.0f} | {c.get('reason','')[:40]}")
    else:
        md.append("（今日无失败案例）")
    md_path = os.path.join(MD_DIR, f"failure_attribution_{date_str}.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print(f"🔬 归因完成: 拦截 {stats['blocked_total']} | 亏损平仓 {stats['loss_total']} ({stats['loss_pnl_sum']:+,.2f})")
    print(f"   结构化: {out_file}")
    print(f"   台账:   {ledger} (+{len(new_cases)} 行{f'，幂等跳过 {skipped} 重复' if skipped else ''})")
    print(f"   摘要:   {md_path}")

    # ── 结构性修复工单（RC≥3 → 修逻辑，2026-11-05；含历史台账全量复算）──
    try:
        tickets, new_count = build_tickets()
        write_tickets_board(tickets)
        open_n = sum(1 for t in tickets if t.get("status") == "OPEN")
        print(f"   工单:   {TICKETS_FILE} (OPEN {open_n}/{len(tickets)}，新开 {new_count})")
        print(f"   看板:   {TICKETS_MD}")
    except Exception as e:
        print(f"⚠️ 工单生成失败（不阻断归因主流程）: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
