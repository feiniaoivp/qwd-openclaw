#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12-07 收盘人工复盘：抽取轨迹中的持仓价格，核对触发线，重写审计与简报。"""
import os
import sys
import json
import glob
import shutil
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DAILY = os.path.join(WORKSPACE, "analysis", "daily")
RT = os.path.join(WORKSPACE, "data", "runtime")
TODAY = "2026-12-07"

PLAN = {
    "600584": {"name": "长电科技", "uncond": "减 200", "stop": 52.26, "cond": ("63.70", "减 200"), "cost": 55.01, "qty": 500},
    "600570": {"name": "恒生电子", "uncond": None, "stop": 20.30, "cond": ("22.25 滞涨", "减 300"), "cost": 21.46, "qty": 1000},
    "300124": {"name": "汇川技术", "uncond": None, "stop": 52.52, "cond": ("57.38", "减 200"), "cost": 55.28, "qty": 500},
    "002335": {"name": "科华数据", "uncond": "减 400", "stop": 23.17, "cond": ("25.45 滞涨", "减 400"), "cost": 24.39, "qty": 1200},
    "600660": {"name": "福耀玻璃", "uncond": None, "stop": 52.28, "cond": ("55.50", "减 200"), "cost": 55.03, "qty": 400},
}


def collect_track():
    """从 jsonl + cron 快照收集 (ts, symbol, price, change_pct)。"""
    pts = {}
    jl = os.path.join(RT, f"intraday_watch_{TODAY.replace('-', '')}.jsonl")
    if os.path.exists(jl):
        for line in open(jl):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            ts = r.get("ts")
            scan = r.get("scan") or {}
            if not isinstance(scan, dict):
                continue
            for s in scan.get("scanned_stocks") or scan.get("quotes") or []:
                _add(pts, ts, s)
            for a in scan.get("alerts") or []:
                _add(pts, ts, a)
    for f in sorted(glob.glob(os.path.join(RT, f"intraday_watch_cron_{TODAY.replace('-', '')}_*.json"))):
        ts = os.path.basename(f).split("_")[-2] + ":" + os.path.basename(f).split("_")[-1].replace(".json", "")
        try:
            r = json.load(open(f))
        except Exception:
            continue
        scan = r.get("scan") if isinstance(r.get("scan"), dict) else r
        if not isinstance(scan, dict):
            continue
        for s in scan.get("scanned_stocks") or scan.get("quotes") or []:
            _add(pts, ts, s)
        for a in scan.get("alerts") or []:
            _add(pts, ts, a)
    return pts


def _add(pts, ts, s):
    sym = s.get("symbol") or s.get("code")
    price = s.get("price")
    if not sym or price in (None, ""):
        return
    try:
        price = float(price)
    except Exception:
        return
    if sym in PLAN:
        pts.setdefault(sym, []).append((ts, price, s.get("change_pct")))


def close_prices():
    f = os.path.join(DAILY, f"{TODAY}_close_scan.json")
    if not os.path.exists(f):
        return {}, {}
    d = json.load(open(f))
    px, sig = {}, {}
    for s in d.get("stocks", []):
        if s.get("symbol") in PLAN:
            px[s["symbol"]] = (s.get("price"), s.get("change_pct"))
            sig[s["symbol"]] = s.get("signal") or {}
    return px, sig


def main():
    pts = collect_track()
    px, sig = close_prices()
    global CLOSE_RAW
    CLOSE_RAW = {}
    f = os.path.join(DAILY, f"{TODAY}_close_scan.json")
    if os.path.exists(f):
        for s in json.load(open(f)).get("stocks", []):
            CLOSE_RAW[s.get("symbol")] = s
    lines_a = []
    lines_a.append(f"# {TODAY} 执行审计\n")
    lines_a.append(f"生成：{datetime.now():%Y-%m-%d %H:%M}（人工复盘版，覆盖 16:01 自动版）\n")
    lines_a.append(f"口径：计划见 `analysis/daily/{TODAY}_trade_plan.md`（价位基准 12-04 收盘）。\n")
    lines_a.append("## 1. 触发条件核对\n")
    lines_a.append("| 标的 | 无条件动作 | 止损 | 条件动作 | 盘中最高 | 盘中最低 | 收盘 | 结论 |")
    lines_a.append("|:---|:---|:---|:---|:---|:---|:---|:---|")
    triggers = []
    for sym, p in PLAN.items():
        tr = pts.get(sym) or []
        prices = [x[1] for x in tr]
        hi = max(prices) if prices else None
        lo = min(prices) if prices else None
        cp = px.get(sym)
        concl = []
        if p["uncond"]:
            concl.append(f"{p['uncond']}（无条件，计划内已设）")
        if lo is not None and lo <= p["stop"]:
            concl.append(f"⚠️ 触及止损 {p['stop']}")
        cond_price = float(p["cond"][0].split()[0])
        if hi is not None and hi >= cond_price:
            concl.append(f"⚠️ 触及条件线 {cond_price} → {p['cond'][1]}")
        if not concl:
            concl.append("未触发")
        if p["uncond"] or (lo is not None and lo <= p["stop"]) or (hi is not None and hi >= cond_price):
            triggers.append((sym, p["name"], "；".join(concl)))
        lines_a.append(
            f"| {sym} {p['name']} | {p['uncond'] or '—'} | {p['stop']} | {p['cond'][0]}({p['cond'][1]}) | "
            f"{hi if hi is not None else '—'} | {lo if lo is not None else '—'} | "
            f"{(str(cp[0]) + ' (' + str(cp[1]) + '%)') if cp else '缺失'} | {'；'.join(concl)} |"
        )
    n_pts = sum(len(v) for v in pts.values())
    covered = sorted(k for k, v in pts.items() if v)
    missing = sorted(k for k in PLAN if not pts.get(k))
    lines_a.append(
        f"\n轨迹覆盖：{n_pts} 个价格点，命中持仓 {len(covered)}/5（{', '.join(covered) or '无'}）"
        f"{'；缺轨迹：' + ', '.join(missing) if missing else ''}。"
    )
    lines_a.append(
        "\n> 口径说明：盯盘器只落盘**触发预警**的票（`intraday_alert` 输出无全池报价），"
        "未触发任何规则的持仓当日无价格点。「盘中最高/最低」为预警触发时的价格，"
        "不等于当日真实高低点；表中「—」应读作「无预警触发」，不是「无数据」。\n"
    )

    lines_a.append("## 2. 收盘状态\n")
    for sym, p in PLAN.items():
        cp = px.get(sym)
        g = sig.get(sym) or {}
        if cp:
            pnl = (cp[0] - p["cost"]) * p["qty"]
            raw = CLOSE_RAW.get(sym, {})
            lines_a.append(
                f"- {sym} {p['name']}：收 {cp[0]}（{cp[1]:+.2f}%）｜{g.get('level', '—')} {g.get('score', '')}｜"
                f"量比 {raw.get('vol_ratio', '—')}｜趋势 {raw.get('trend', '—')}｜"
                f"支撑 {raw.get('support', '—')} / 压力 {raw.get('resistance', '—')}｜"
                f"成本 {p['cost']} × {p['qty']} 股，浮盈 {pnl:+.0f} 元"
            )
            if g.get('risks'):
                lines_a.append(f"  - 风险：{g.get('risks')}")
        else:
            lines_a.append(f"- {sym} {p['name']}：收盘数据缺失")

    lines_a.append("\n## 3. 待人工确认\n")
    lines_a.append("- 长电减 200、科华减 400 是否成交，须对照 `data/portfolio_sim_trades.json` 当日记录核实：")
    lines_a.append("  ```bash")
    lines_a.append(f"  python3 -c \"import json;d=json.load(open('data/portfolio_sim_trades.json'));print([t for t in d if str(t.get('date','')).startswith('{TODAY}')])\"")
    lines_a.append("  ```")
    lines_a.append("- 若计划与执行出现偏差，在此写明：偏差项 / 原因 / 事后对错。")

    lines_a.append("\n## 4. 计划对错初步判断\n")
    lines_a.append("（按实际走势逐条对照）\n")
    for sym, p in PLAN.items():
        cp = px.get(sym)
        if not cp:
            continue
        g = sig.get(sym) or {}
        chg = cp[1]
        if p["uncond"]:
            lines_a.append(
                f"- **{sym} {p['name']} {p['uncond']}**：当日 {chg:+.2f}%，信号 {g.get('level')} {g.get('score')}。"
                f"{'减仓方向与走势一致（下跌）→ 判断对' if chg < 0 else '减仓后当日反弹 → 减早，但风险敞口优先可接受'}"
            )
        else:
            lines_a.append(
                f"- **{sym} {p['name']} 持有**：当日 {chg:+.2f}%，信号 {g.get('level')} {g.get('score')}。"
                f"{'持有正确' if chg >= 0 else '持有被动（未触止损，方向偏弱）'}"
            )
    lines_a.append("\n### 五条观察名单核对\n")
    lines_a.append("（见 `%s_close_scan.json`，此处仅列关键结论）\n" % TODAY)

    out_a = os.path.join(DAILY, f"{TODAY}_execution_audit.md")
    if os.path.exists(out_a):
        shutil.copy(out_a, out_a + ".bak." + datetime.now().strftime("%Y%m%d_%H%M"))
    open(out_a, "w").write("\n".join(lines_a))
    print("✅ 审计已写", out_a, os.path.getsize(out_a))
    print("触发项:", len(triggers))
    for t in triggers:
        print(" -", t[0], t[1], t[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
