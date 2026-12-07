#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_intents.py — 人工交易计划「无条件动作」→ 交易意向接线（2026-12-07）

背景（.learnings/ERRORS.md#ERR-20261207-PlanNotWiredToEngine）：
    引擎全仓只有 auto_executor._plan_blocks_signal 读 {date}_trade_plan.md，且只做
    「禁买/禁卖」拦截，从不读「减 200 / 无条件」这类动作 → 计划写得再具体也没人执行，
    连续两日「计划执行率 0」被误判为管道故障。

本模块补上唯一缺的那条腿：
    计划（引擎托管栏） → PENDING 意向 → 次日开盘执行（复用 auto_executor 消费腿）

设计约束：
1. **只解析 `<!-- plan-intents:begin -->` / `<!-- plan-intents:end -->` 标记块内的机读行**，
   自由文本散文一律不解析（散文里的条件措辞永远不可靠）。
2. 机读行格式（每行一条）：
       - 600584 长电科技 | SELL 200 | unconditional | 长电减200（无条件）
       - 600584 长电科技 | SELL 200 | cond:滞涨 | 触22.25滞涨才减
   - unconditional → 生成 PENDING 意向（次日开盘价成交）
   - cond:xxx      → 不生成意向，只写 reports/plan_execution_{date}.md 供人工盯
3. **零 `shares` 的 SELL = 清仓**（沿用引擎语义）。
4. **无条件卖方意向打 force_stop 章**（2026-12-07 用户批准）：
   - 理由 A：计划已判定「不再等条件」，人类判断优先于引擎当日信号
   - 理由 B：绕过 fib_targets 分批止盈（否则「减 200」会被截成 `斐波止盈 1.272 (50%)`，
     12-07 隔离回测实测：给长电塞减 200 意向，成交为 SELL 100 @57.9）
   - 理由 C：绕过「卖出仅在有持仓时可执行」的同标的二次检查
   注意这不是真止损：意向里 `plan_action=True` 区分来源；成交后不影响 ATR 止损位。
4b. **无条件买入意向**：解析后可生成，但**默认不生成**（`allow_buy=False`），
   因引擎买入侧有 035 三因素门控 / 哑铃约束 / tier 过滤，计划层面的买入
   未经这些门控直接排队 = 绕过风控。需要显式 `allow_buy=True` 才生成。
5. **幂等**：同一 (date, sym, action) 已存在 PENDING 意向 → 跳过，不重复排队。
6. **解析失败必须可见**：标记块内出现无法解析的行 → 记录告警 + 退出码 1，
   禁止静默跳过（否则又是「计划写了、没人管」）。
7. 写意向文件前 `.bak` 备份；文件名 `data/runtime/trade_intents/{date}_intents.json`。

用法:
    python3 analysis/plan_intents.py --date 2026-12-08            # 生成次日开盘意向
    python3 analysis/plan_intents.py --date 2026-12-08 --dry-run  # 只打印
    python3 analysis/plan_intents.py --date 2026-12-08 --plan <其他计划文件路径>
    python3 analysis/plan_intents.py --selftest                   # 对抗自测

退出码: 0 = 成功（含"无标记块/无无条件动作"）/ 1 = 解析失败或写盘失败
"""
import os
import re
import sys
import json
import shutil

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

INTENTS_DIR = os.path.join(WORKSPACE, "data", "runtime", "trade_intents")
DAILY_DIR = os.path.join(WORKSPACE, "analysis", "daily")

BEGIN = "<!-- plan-intents:begin -->"
END = "<!-- plan-intents:end -->"

# 「- 600584 长电科技 | SELL 200 | unconditional | 理由文本」
_ROW_RX = re.compile(
    r"^\s*[-*]\s*(?P<sym>\d{6})\s+(?P<name>\S+?)\s*\|\s*"
    r"(?P<act>BUY|SELL)\s*(?P<shares>\d*)\s*\|\s*"
    r"(?P<cond>[^|]+?)\s*\|\s*(?P<reason>.*)$"
)


def _parse_block(text):
    """返回 (rows, errors)。只解析标记块；无标记块返回 ([], ['NO_BLOCK'])。"""
    m = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), text, re.S)
    if not m:
        return [], ["NO_BLOCK"]
    rows, errors = [], []
    for raw in m.group(1).splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("|"):
            continue  # 空行/注释/表头分隔
        hit = _ROW_RX.match(raw)
        if not hit:
            errors.append(f"无法解析: {raw[:120]}")
            continue
        cond = hit.group("cond").strip()
        rows.append({
            "symbol": hit.group("sym"),
            "name": hit.group("name"),
            "action": "卖出" if hit.group("act") == "SELL" else "买入",
            "shares": int(hit.group("shares") or 0),
            "condition": cond,
            "unconditional": cond.lower() in ("unconditional", "无条件"),
            "reason": (hit.group("reason") or "").strip(),
        })
    return rows, errors


def _load_pending(fp):
    if not os.path.exists(fp):
        return {}
    try:
        with open(fp, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as e:
        print(f"⚠️ 既有意向文件读取失败 {os.path.basename(fp)}: {e}", file=sys.stderr)
        return {}


def build_intents(rows, allow_buy=False):
    """把解析行转成意向 dict；返回 (intents, notes)。notes 记跳过/告警条目。"""
    intents, notes = {}, []
    for r in rows:
        if not r["unconditional"]:
            notes.append(f"COND {r['symbol']} {r['name']}: 条件单不自动排队（{r['condition']}）")
            continue
        if r["action"] == "买入" and not allow_buy:
            notes.append(f"BUY_SKIP {r['symbol']} {r['name']}: 买入意向默认不生成（绕过 035 门控）")
            continue
        intent = {
            "name": r["name"],
            "action": r["action"],
            "reason": f"[计划无条件] {r['reason']}".strip(),
            "bucket": None,          # 由执行日 pos 补齐，不在此臆猜
            "strategy": "plan",
            "created_at": None,      # 由调用方填
            "status": "PENDING",
            "plan_action": True,
            "plan_shares": r["shares"] or None,
        }
        if r["action"] == "卖出":
            # 参见模块头注释 4.：无条件卖 = 人类判断优先于引擎信号，需穿透 fib 分批止盈
            intent["force_stop"] = True
            intent["type"] = "PLAN_UNCONDITIONAL"
        intents[r["symbol"]] = intent
    return intents, notes


def write_intents(date_str, intents, dry_run=False):
    fp = os.path.join(INTENTS_DIR, f"{date_str}_intents.json")
    existing = _load_pending(fp)
    merged = dict(existing)
    added = []
    for sym, it in intents.items():
        cur = merged.get(sym)
        if isinstance(cur, dict) and cur.get("status") == "PENDING" and cur.get("action") == it["action"]:
            added.append(f"SKIP {sym} {it['name']}: 已有同向 PENDING，幂等跳过")
            continue
        merged[sym] = it
        added.append(f"QUEUE {sym} {it['name']} {it['action']} {it.get('plan_shares') or '全部'}")
    if dry_run:
        return fp, added, merged
    os.makedirs(INTENTS_DIR, exist_ok=True)
    if os.path.exists(fp):
        shutil.copy2(fp, fp + f".bak-{date_str}-planintents")
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    return fp, added, merged


def write_report(date_str, rows, notes, added, dry_run=False):
    """落盘一份人读对账表，供盘后判「计划 vs 意向 vs 成交」。"""
    fp = os.path.join(DAILY_DIR, f"{date_str}_plan_execution.md")
    lines = [
        f"# 计划→意向对账 | {date_str}",
        "",
        "> 由 `analysis/plan_intents.py` 生成。无条件动作 → PENDING 意向（次日开盘价成交）；",
        "> 条件动作不自动排队，需人工盯。判执行对错时把本表与 `portfolio_sim_trades.json` 对照。",
        "",
        "## 计划条目",
        "",
        "| 代码 | 名称 | 动作 | 股数 | 条件 | 结果 |",
        "|:--|:--|:--|--:|:--|:--|",
    ]
    q_map = {a.split()[1]: a for a in added if a.startswith(("QUEUE", "SKIP"))}
    for r in rows:
        res = q_map.get(r["symbol"], "—")
        lines.append(
            f"| {r['symbol']} | {r['name']} | {r['action']} | {r['shares'] or '全部'} | "
            f"{r['condition']} | {res} |"
        )
    lines += ["", "## 告警 / 备注", ""]
    lines += [f"- {n}" for n in notes] or ["- 无"]
    if dry_run:
        return fp, "\n".join(lines)
    os.makedirs(DAILY_DIR, exist_ok=True)
    if os.path.exists(fp):
        shutil.copy2(fp, fp + ".bak")
    with open(fp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return fp, "\n".join(lines)


def main(argv):
    from datetime import datetime

    date_str = None
    plan_path = None
    dry_run = False
    allow_buy = False
    for i, a in enumerate(argv):
        if a == "--date" and i + 1 < len(argv):
            date_str = argv[i + 1]
        elif a == "--plan" and i + 1 < len(argv):
            plan_path = argv[i + 1]
        elif a == "--dry-run":
            dry_run = True
        elif a == "--allow-buy":
            allow_buy = True
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")
    plan_path = plan_path or os.path.join(DAILY_DIR, f"{date_str}_trade_plan.md")

    if not os.path.exists(plan_path):
        print(f"ℹ️ 计划文件不存在: {plan_path} → 无意向可生成")
        return 0
    with open(plan_path, encoding="utf-8") as f:
        text = f.read()

    rows, errors = _parse_block(text)
    if errors == ["NO_BLOCK"]:
        print(f"ℹ️ 计划无 {BEGIN} 标记块（散文动作不自动执行，按设计）")
        return 0
    hard_errors = [e for e in errors if e != "NO_BLOCK"]

    intents, notes = build_intents(rows, allow_buy=allow_buy)
    now_iso = datetime.now().isoformat()
    for it in intents.values():
        it["created_at"] = now_iso

    fp, added, merged = write_intents(date_str, intents, dry_run=dry_run)
    rfp, _body = write_report(date_str, rows, notes + hard_errors, added, dry_run=dry_run)

    tag = "[dry-run] " if dry_run else ""
    print(f"{tag}计划: {plan_path} | 解析 {len(rows)} 条，无条件 {len(intents)} 条")
    for a in added:
        print(f"  {a}")
    for n in notes:
        print(f"  {n}")
    for e in hard_errors:
        print(f"  ❌ {e}", file=sys.stderr)
    print(f"{tag}意向文件: {fp}")
    print(f"{tag}对账表: {rfp}")
    if not dry_run:
        print("=====PLAN_INTENTS_RESULT=====")
        print(json.dumps({"date": date_str, "queued": [a.split()[1] for a in added if a.startswith("QUEUE")],
                          "errors": hard_errors}, ensure_ascii=False))
    return 1 if hard_errors else 0


def selftest():
    """对抗自测：标记块缺失 / 条件单不排队 / 买入默认跳过 / 清仓 shares=0 / 坏行 exit1 / 幂等。"""
    import tempfile
    global INTENTS_DIR, DAILY_DIR
    ok = True

    def _chk(label, cond):
        nonlocal ok
        print(("✅" if cond else "❌") + " " + label)
        ok = ok and cond

    # 1. 无标记块
    rows, errs = _parse_block("# 计划\n- 600584 长电 | SELL 200 | unconditional | x\n")
    _chk("无标记块 → NO_BLOCK 且 0 行", errs == ["NO_BLOCK"] and rows == [])

    # 2. 正常块（无条件卖 + 条件卖 + 无条件买）
    text = f"""{BEGIN}
- 600584 长电科技 | SELL 200 | unconditional | 无条件减200
- 002335 科华数据 | SELL 400 | cond:滞涨 | 25.45滞涨才减
- 600660 福耀玻璃 | BUY 300 | unconditional | 补仓
- 300124 汇川技术 | SELL | unconditional | 清仓
{END}"""
    rows, errs = _parse_block(text)
    _chk("标记块解析 4 行 0 错", len(rows) == 4 and errs == [])
    _chk("条件单识别", any(r["symbol"] == "002335" and not r["unconditional"] for r in rows))
    _chk("清仓 shares=0", any(r["symbol"] == "300124" and r["shares"] == 0 for r in rows))

    intents, notes = build_intents(rows, allow_buy=False)
    _chk("无条件卖生成意向", "600584" in intents and intents["600584"]["force_stop"])
    _chk("条件单不生成", "002335" not in intents)
    _chk("买入默认跳过", "600660" not in intents and any("BUY_SKIP" in n for n in notes))
    _chk("plan_action 章", intents["600584"].get("plan_action") is True)

    # 3. 坏行 → hard error
    rows, errs = _parse_block(f"{BEGIN}\n- 乱七八糟的行\n{END}")
    _chk("坏行报错", len(errs) == 1 and rows == [])

    # 4. 幂等 + 写盘
    tmp = tempfile.mkdtemp(prefix="planintent_", dir=os.path.join(WORKSPACE, ".openclaw", "tmp"))
    INTENTS_DIR = os.path.join(tmp, "intents")
    DAILY_DIR = os.path.join(tmp, "daily")
    fp, added, _ = write_intents("2099-01-02", intents)
    fp2, added2, _ = write_intents("2099-01-02", intents)
    _chk("二次写盘全部幂等跳过", all(a.startswith("SKIP") for a in added2) and added2)
    data = json.load(open(fp, encoding="utf-8"))
    _chk("落盘内容正确", data["600584"]["status"] == "PENDING")
    _chk("写前 .bak 存在", os.path.exists(fp + ".bak-2099-01-02-planintents"))
    shutil.rmtree(tmp, ignore_errors=True)
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main(sys.argv[1:]))
