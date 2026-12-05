#!/usr/bin/env python3
"""sync_stops_to_state.py — 把外部止损判定写回 state 的 _stop 字段（强制止损的「弹药」）

============================================================
背景（2026-12-05 复盘）
============================================================
portfolio_executor.py 的 _stop 拦截器本身没问题，但全仓 grep 只有「读 _stop」和
「复位为 False」两处，**没有任何脚本会把它设为 True** → 机制空转，靠人工手改 state
（不可审计、易手误）。本脚本补上写入端。

============================================================
三重来源（合并取并集，任一触发即武装；默认**不做减法**，防横跳）
============================================================
1. close_scan：读 analysis/daily/{data_date}_close_scan.json，对每只持仓
   `close <= stop_long`（即外部扫描的长线止损位）→ 武装。
2. risk_030：读 next_day_sim（data/next_day_sim_{d}.json 优先，回退
   data/next_day_sim/{d}.json）的 stop_loss_map；`close <= stop` → 武装。
3. state._stop 已为 True 的与外部 re-arm 失败时的**保守保留**（见下）

解除（disarm）只在**外部判定明确给出止损位且现价高于它**时进行，
避免「数据缺口 = 自动解除止损」这种最危险的静默失效。

============================================================
安全约束
============================================================
- 写前 .bak（按日唯一），写后读回校验；
- 只关心**当前持仓**（position=True 且 shares>0），空仓一律跳过；
- 只改 _stop/_stop_price/_stop_set_at/_stop_source 四个字段，不碰资金/持仓；
- 任何异常都要可见（不静默）。
- DEBUG：`--dry-run` 只看不写。

============================================================
用法
============================================================
    python3 scripts/sync_stops_to_state.py                     # 自动选最新 close_scan
    python3 scripts/sync_stops_to_state.py --close-scan path   # 指定 close_scan JSON
    python3 scripts/sync_stops_to_state.py --dry-run           # 只打印不写
    python3 scripts/sync_stops_to_state.py --date 2026-12-05    # 按日期找 close_scan / sim
"""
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

STATE_FILE = os.path.join(WORKSPACE, "data", "portfolio_sim_state.json")
DAILY_DIR = os.path.join(WORKSPACE, "analysis", "daily")
DATA_DIR = os.path.join(WORKSPACE, "data")

# 止损价跳变保护：同一持仓单次调整幅度超过该比例视为数据异常，拒绝武装（防脏数据砍仓）
MAX_STOP_JUMP_PCT = float(os.getenv("MAX_STOP_JUMP_PCT", "0.25"))


def _load_json(fp):
    with open(fp, "r", encoding="utf-8") as f:
        return json.load(f)


def _latest_close_scan():
    files = sorted(glob.glob(os.path.join(DAILY_DIR, "*_close_scan.json")))
    return files[-1] if files else None


def _load_close_scan(path=None, date=None):
    """返回 {symbol: {"stop_long": float, "price": float, "name": str}}, 数据源描述"""
    fp = path
    if fp is None:
        fp = os.path.join(DAILY_DIR, f"{date}_close_scan.json") if date else _latest_close_scan()
    if not fp or not os.path.exists(fp):
        print(f"⚠️ [sync-stops] close_scan 不存在: {fp}，跳过来源 1")
        return {}, None
    try:
        d = _load_json(fp)
    except Exception as e:
        print(f"⚠️ [sync-stops] close_scan 解析失败 {fp}: {e}，跳过来源 1")
        return {}, None
    out = {}
    for s in d.get("stocks") or []:
        if not isinstance(s, dict):
            continue
        sym = str(s.get("symbol") or "")
        if not sym:
            continue
        out[sym] = {
            "name": s.get("name") or sym,
            "price": s.get("price"),
            "stop_long": s.get("stop_long"),
            "scan_error": bool(s.get("scan_error")),
        }
    return out, os.path.basename(fp)


def _find_next_day_sim(date=None):
    cands = []
    if date:
        cands = [os.path.join(DATA_DIR, f"next_day_sim_{date}.json"),
                 os.path.join(DATA_DIR, "next_day_sim", f"{date}.json")]
        cands = [c for c in cands if os.path.exists(c)]
    if not cands:
        a = sorted(glob.glob(os.path.join(DATA_DIR, "next_day_sim_*.json")))
        b = sorted(glob.glob(os.path.join(DATA_DIR, "next_day_sim", "*.json")))
        cands = (a + b)[-1:]
    return cands[0] if cands else None


def _load_stop_loss_map(date=None):
    fp = _find_next_day_sim(date)
    if not fp:
        print("⚠️ [sync-stops] next_day_sim 不存在，跳过来源 2")
        return {}, None
    try:
        d = _load_json(fp)
    except Exception as e:
        print(f"⚠️ [sync-stops] next_day_sim 解析失败 {fp}: {e}，跳过来源 2")
        return {}, None
    m = d.get("stop_loss_map") or {}
    out = {}
    for k, v in m.items():
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if fv > 0:
            out[str(k).zfill(6)] = fv
    return out, os.path.basename(fp)


def _backup(fp, suffix):
    bak = f"{fp}.bak-sync-stops-{suffix}"
    if not os.path.exists(bak):
        shutil.copy2(fp, bak)
        print(f"🗂️ [sync-stops] 已备份 → {os.path.basename(bak)}")
    return bak


def main(argv):
    dry = "--dry-run" in argv
    date = None
    scan_path = None
    for i, a in enumerate(argv):
        if a == "--date" and i + 1 < len(argv):
            date = argv[i + 1]
        if a in ("--close-scan", "--close_scan") and i + 1 < len(argv):
            scan_path = argv[i + 1]

    if not os.path.exists(STATE_FILE):
        print(f"🔴 [sync-stops] state 不存在: {STATE_FILE}")
        return 1
    state = _load_json(STATE_FILE)
    positions = state.get("positions") or {}

    scan, scan_src = _load_close_scan(scan_path, date)
    sim_map, sim_src = _load_stop_loss_map(date)
    held = {s: p for s, p in positions.items() if p.get("position") and (p.get("shares") or 0) > 0}
    print(f"📊 [sync-stops] 持仓 {len(held)} 只 | 来源1 close_scan={scan_src or '无'} "
          f"({len(scan)} 只) | 来源2 next_day_sim={sim_src or '无'} ({len(sim_map)} 只)")

    now_iso = datetime.now().isoformat(timespec="seconds")
    armed, released, kept, skipped = [], [], [], []

    for sym, pos in held.items():
        name = pos.get("name") or sym
        was = bool(pos.get("_stop", False))
        ref_close = pos.get("_last_close")

        cands = []  # [(来源, 止损价)]
        s1 = scan.get(sym) or {}
        if s1 and not s1.get("scan_error"):
            if ref_close is None:
                ref_close = s1.get("price")
            if s1.get("stop_long"):
                cands.append(("close_scan", float(s1["stop_long"])))
        if sym in sim_map:
            cands.append(("next_day_sim", sim_map[sym]))

        if not cands:
            kept.append(f"{name}(无外部止损位, 保持 {'ON' if was else 'OFF'})")
            continue
        if ref_close is None:
            kept.append(f"{name}(无收盘价, 保持 {'ON' if was else 'OFF'})")
            continue
        ref_close = float(ref_close)

        # 触发集合：现价已跌破的止损位（取最高的一档作为生效止损价）
        breached = [(src, sp) for src, sp in cands if ref_close <= sp]
        # 数据跳变保护：止损价偏离现价过大视为脏数据
        sane = [(src, sp) for src, sp in breached if sp / ref_close - 1 <= MAX_STOP_JUMP_PCT]
        if breached and not sane:
            skipped.append(f"{name}(止损位跳变>25%, 拒绝武装: "
                           f"{', '.join(f'{s}={p:.2f}' for s, p in breached)} vs close {ref_close:.2f})")
            continue

        if sane:
            src, sp = max(sane, key=lambda t: t[1])
            pos["_stop"] = True
            pos["_stop_price"] = round(sp, 4)
            pos["_stop_set_at"] = now_iso
            pos["_stop_source"] = f"{src}@{datetime.now().strftime('%Y-%m-%d')}"
            armed.append(f"{name}({sym}) close {ref_close:.2f} ≤ {src}止损 {sp:.2f}")
        else:
            lowest = min(sp for _, sp in cands)
            if was and ref_close > lowest:
                pos["_stop"] = False
                for _k in ("_stop_price", "_stop_set_at", "_stop_source"):
                    pos.pop(_k, None)
                released.append(f"{name}({sym}) close {ref_close:.2f} > 止损 {lowest:.2f}")
            else:
                pos.setdefault("_stop", False)
                kept.append(f"{name}({sym}) close {ref_close:.2f} > 止损 {lowest:.2f} "
                            f"(保持 {'ON' if was else 'OFF'})")

    for label, items in (("🛑 武装", armed), ("✅ 解除", released), ("➖ 保持", kept), ("⏭️ 跳过", skipped)):
        if items:
            print(f"{label} {len(items)}:")
            for it in items:
                print(f"   - {it}")

    if dry:
        print("🔍 [sync-stops] --dry-run，未写盘")
        return 0
    if not (armed or released):
        print("✅ [sync-stops] 无需变更，state 未改写")
        return 0

    _backup(STATE_FILE, datetime.now().strftime("%Y%m%d-%H%M%S"))
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)
    chk = _load_json(STATE_FILE).get("positions") or {}
    diff = [s for s in positions if bool(chk.get(s, {}).get("_stop")) != bool(positions.get(s, {}).get("_stop"))]
    if diff:
        print(f"🔴 [sync-stops] 写后校验不一致: {diff}")
        return 1
    on = [s for s, p in chk.items() if p.get("_stop")]
    print(f"✅ [sync-stops] 写盘完成，_stop=True {len(on)} 只: {','.join(on) or '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
