#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12-07 收盘总结（一次性）—— 只落盘，不推送。

产出：
  analysis/daily/2026-12-07_execution_audit.md   计划执行审计（触发/执行/对错）
  analysis/daily/2026-12-07_eod_brief.md         盘后简报

来源：
  - data/runtime/intraday_watch_20261207.jsonl   自启盯盘器（10min 一轮）
  - data/runtime/intraday_watch_cron_*.json      cron 兜底快照
  - analysis/daily/2026-12-07_close_scan.json    收盘扫描（缺失则先跑 close_scan_v2）
  - data/intraday_alert_state.json               预警触发留痕
"""
import json
import os
import sys
import subprocess
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DATE = "2026-12-07"
DAILY = os.path.join(WORKSPACE, "analysis", "daily")
RUNTIME = os.path.join(WORKSPACE, "data", "runtime")
AUDIT = os.path.join(DAILY, f"{DATE}_execution_audit.md")
BRIEF = os.path.join(DAILY, f"{DATE}_eod_brief.md")

# 12-07 计划的触发条件（与 analysis/daily/2026-12-07_trade_plan.md 一致）
PLAN = {
    "600584": {"name": "长电科技", "shares": 500, "uncond": "减 200（无条件）",
               "stop": 52.26, "cond": [("break_above", 63.70, "减 200")], "stop_action": "余 300 清"},
    "600570": {"name": "恒生电子", "shares": 1000, "uncond": None,
               "stop": 20.30, "cond": [("break_above", 22.25, "滞涨减 300")], "stop_action": "当日清 1000"},
    "300124": {"name": "汇川技术", "shares": 500, "uncond": None,
               "stop": 52.52, "cond": [("break_above", 57.38, "减 200")], "stop_action": "清 500"},
    "002335": {"name": "科华数据", "shares": 1200, "uncond": "减 400（无条件）",
               "stop": 23.17, "cond": [("break_above", 25.45, "再滞涨减 400")], "stop_action": "清仓"},
    "600660": {"name": "福耀玻璃", "shares": 400, "uncond": None,
               "stop": 52.28, "cond": [("break_above", 55.50, "减 200")], "stop_action": "清 400"},
}


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def load_jsonl(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def kb_bytes(path):
    return os.path.getsize(path) if os.path.exists(path) else None


def parse_quotes(rec):
    """从 close_scan --intraday 输出里抽 symbol -> {price, change_pct}"""
    out = {}
    scan = rec.get("scan") or {}
    for key in ("stocks", "results", "items", "data"):
        arr = scan.get(key)
        if isinstance(arr, list):
            for it in arr:
                sym = str(it.get("symbol") or it.get("code") or "")
                if sym:
                    out[sym] = {"price": it.get("price") or it.get("close"),
                                "change_pct": it.get("change_pct")}
            break
    if not out and isinstance(scan, dict):
        for k, v in scan.items():
            if isinstance(v, dict) and k.isdigit() and len(k) == 6:
                out[k] = {"price": v.get("price") or v.get("close"),
                          "change_pct": v.get("change_pct")}
    return out


def main():
    os.makedirs(RUNTIME, exist_ok=True)
    # 交易时段守卫：15:05 之后才允许补跑 close_scan（开盘前跑只会拿到昨收价并污染当日产物）
    now = datetime.now()
    if (now.hour, now.minute) < (15, 5):
        log(f"未到收盘时段（现在 {now:%H:%M}），拒绝执行以免补跑出昨收占位产物")
        return 2
    log("开始 12-07 收盘总结")

    close_json = os.path.join(DAILY, f"{DATE}_close_scan.json")
    if not os.path.exists(close_json):
        log("close_scan 缺失，补跑")
        r = subprocess.run([sys.executable, os.path.join(WORKSPACE, "analysis", "close_scan_v2.py")],
                           cwd=WORKSPACE, capture_output=True, text=True)
        log(f"close_scan rc={r.returncode}")
        if r.returncode != 0:
            log((r.stderr or "")[-600:])

    # 当日盯盘轨迹（自启 + cron 兜底）
    rows = load_jsonl(os.path.join(RUNTIME, "intraday_watch_20261207.jsonl"))
    cron_files = sorted(f for f in os.listdir(RUNTIME) if f.startswith("intraday_watch_cron_20261207"))
    for cf in cron_files:
        try:
            with open(os.path.join(RUNTIME, cf), encoding="utf-8") as f:
                rows.append({"ts": cf.replace("intraday_watch_cron_", "").replace(".json", ""),
                             "scan": json.load(f)})
        except Exception as e:
            log(f"读 cron 快照失败 {cf}: {e}")
    log(f"轨迹轮次 {len(rows)}（jsonl {len(load_jsonl(os.path.join(RUNTIME,'intraday_watch_20261207.jsonl')))} + cron {len(cron_files)}）")

    # 每只持仓的当日轨迹
    traj = {s: [] for s in PLAN}
    for rec in rows:
        q = parse_quotes(rec)
        for s in PLAN:
            if s in q and q[s]["price"]:
                traj[s].append((rec.get("ts", "?"), q[s]["price"], q[s].get("change_pct")))

    # 收盘信号
    close = {}
    if os.path.exists(close_json):
        try:
            with open(close_json, encoding="utf-8") as f:
                cd = json.load(f)
            for it in cd.get("stocks", cd.get("results", [])):
                sym = str(it.get("symbol") or it.get("code") or "")
                if sym:
                    close[sym] = it
        except Exception as e:
            log(f"解析 close_scan 失败: {e}")

    lines = [f"# {DATE} 执行审计", "",
             f"生成：{datetime.now():%F %H:%M}", "",
             "口径：计划见 `analysis/daily/{d}_trade_plan.md`（价位基准 12-04 收盘）。".format(d=DATE),
             "", "## 1. 触发条件核对", "",
             "| 标的 | 无条件动作 | 止损 | 条件动作 | 当日轨迹 | 是否触发 |", "|:---|:---|:---|:---|:---|---:|"]
    triggered = []
    for sym, p in PLAN.items():
        t = traj[sym]
        if t:
            lo = min(x[1] for x in t)
            hi = max(x[1] for x in t)
            rng = f"{lo:.2f} ~ {hi:.2f}（{len(t)} 轮）"
        else:
            rng = "无轨迹"
        hit = []
        if t and lo <= p["stop"]:
            hit.append(f"破止损 {p['stop']}")
        for kind, lv, act in p["cond"]:
            if t and hi >= lv:
                hit.append(f"触 {lv} → {act}")
        if p["uncond"]:
            hit.append(p["uncond"] + "（计划内，需人工执行）")
        if hit:
            triggered.append((sym, p["name"], hit))
        lines.append(f"| {sym} {p['name']} | {p['uncond'] or '—'} | {p['stop']} | "
                     f"{'；'.join(f'{lv}({a})' for _, lv, a in p['cond']) or '—'} | {rng} | {'、'.join(hit) or '未触发'} |")

    lines += ["", "## 2. 收盘状态", ""]
    for sym, p in PLAN.items():
        c = close.get(sym) or {}
        if c:
            lines.append(f"- {sym} {p['name']}：收 {c.get('close') or c.get('price')} "
                         f"（{(c.get('change_pct') or 0):+.2f}%），信号 {c.get('signal') or c.get('label') or '—'}")
        else:
            lines.append(f"- {sym} {p['name']}：收盘数据缺失")

    lines += ["", "## 3. 待人工确认", "",
              "- 上面「计划内需执行」的动作是否实际成交，须对照 `data/portfolio_sim_trades.json` 当日记录核实。",
              "- 若计划与执行出现偏差，在此写明：偏差项 / 原因 / 事后对错。", "",
              "## 4. 计划对错初步判断", "", "- （收盘后按实际走势补写；本节由人工复盘填写，未自动生成）", ""]

    _write(AUDIT, "\n".join(lines))

    # 简报
    bl = [f"# {DATE} 盘后简报", "", f"生成：{datetime.now():%F %H:%M}", "",
          "## 计划执行", ""]
    if triggered:
        for sym, name, hit in triggered:
            bl.append(f"- {sym} {name}：{'、'.join(hit)}")
    else:
        bl.append("- 全天无触发条件命中")
    bl += ["", "## 持仓收盘", ""]
    for sym, p in PLAN.items():
        c = close.get(sym) or {}
        if c:
            bl.append(f"- {sym} {p['name']} 收 {c.get('close') or c.get('price')}（{(c.get('change_pct') or 0):+.2f}%）")
    bl += ["", "## 缺口与待办", "",
           f"- 盯盘轨迹轮次：{len(rows)}（若明显偏少，需在明日改用 cron 兜底）",
           "- 12-05 收盘扫描仍缺失，周线口径存在断档", ""]
    _write(BRIEF, "\n".join(bl))

    log(f"✅ 已写 {AUDIT}（{kb_bytes(AUDIT)} 字节）")
    log(f"✅ 已写 {BRIEF}（{kb_bytes(BRIEF)} 字节）")
    log(f"触发项 {len(triggered)} 条")
    return 0


def _write(path, text):
    if os.path.exists(path):
        import shutil
        shutil.copy2(path, path + f".bak.{datetime.now():%Y%m%d_%H%M%S}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    sys.exit(main())
