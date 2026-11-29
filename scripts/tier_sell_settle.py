#!/usr/bin/env python3
"""tier1 择时卖出抑制台账：结算被拦卖出的持仓后续 T+5 表现（判决日历轨道 4）。

数据源（零新增生产 hook，只读推导）：
  - 拦截记录: data/tier_suppressed_signals.jsonl（portfolio_core._log_tier_suppression 落盘，
    含 date/symbol/from_action/orig_reason/price）
  - 价格: data/stock_data/{code}.csv（watchlist 全历史，date,open,high,low,close,volume）
          兜底 data/universe/daily/{sh,sz,bj}{code}.csv

台账: data/universe/tier_sell_ledger.json —— 每条被 tier1 拦截的卖出记录：
  date, symbol, name, orig_reason, close_at_block, settled, settle_date, ret5, maxdd5(真实 low 口径)
裁决问题：被拦卖出的持仓后续 T+5 显著为正 = tier1 政策省钱；显著为负 = 政策烧钱
（DECISION_CALENDAR 修订 3，commit 439a46c）。

用法: python3 scripts/tier_sell_settle.py            # 结算 + 汇总打印（report-only，链尾安全 exit 0）
"""
import os
import sys
import json
import glob

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np

from analysis.service import get_trading_days  # 交易日 SSOT

SUPPRESS_PATH = os.path.join(WORKSPACE, "data", "tier_suppressed_signals.jsonl")
LEDGER_PATH = os.path.join(WORKSPACE, "data", "universe", "tier_sell_ledger.json")
STOCK_DIR = os.path.join(WORKSPACE, "data", "stock_data")
LAKE_DIR = os.path.join(WORKSPACE, "data", "universe", "daily")
HORIZON = 5


def _bak(path):
    if os.path.exists(path):
        import shutil
        shutil.copy2(path, path + ".bak")


def _position_timeline():
    """从成交流水重建每 symbol 的 {date: 收盘后持股}——空仓幻影过滤的依据。"""
    tp = os.path.join(WORKSPACE, "data", "portfolio_sim_trades.json")
    tl = []
    if os.path.exists(tp):
        try:
            d = json.load(open(tp, encoding="utf-8"))
            tl = d if isinstance(d, list) else d.get("trades") or []
        except Exception:
            tl = []
    timeline = {}
    shares = {}
    for x in sorted(tl, key=lambda x: x.get("date") or ""):
        sym = x.get("symbol")
        act = x.get("action") or x.get("side")
        sh = x.get("shares") or 0
        shares[sym] = shares.get(sym, 0) + (sh if act == "BUY" else -sh)
        timeline.setdefault(sym, {})[x.get("date")] = shares[sym]
    return timeline


def _held_eod(timeline, sym, d):
    tl = timeline.get(sym) or {}
    last = 0
    for td in sorted(tl):
        if td <= d:
            last = tl[td]
        else:
            break
    return last > 0


def load_suppressed_sells(timeline=None):
    """读取 tier1 被拦卖出，按 (date, symbol) 去重取当日最后一条。"""
    if not os.path.exists(SUPPRESS_PATH):
        return []
    seen = {}
    with open(SUPPRESS_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("tier") != "tier1" or r.get("from_action") != "卖出":
                continue
            key = (r.get("date"), r.get("symbol"))
            if not key[0] or not key[1]:
                continue
            seen[key] = r  # 后写覆盖 = 当日最后一条
    out = []
    for k, v in sorted(seen.items()):
        rec = dict(date=k[0], symbol=k[1], **{kk: v.get(kk) for kk in ("name", "orig_reason", "price")})
        # 🔴 v2 空仓幻影过滤（2026-11-29）：tier1 过滤对无持仓信号也留痕——
        # 空仓时的「被拦卖出」没有真实反事实（仓位不存在，执行卖出=无操作），
        # 计入政策成本会双向污染（上涨期假省钱/下跌期假烧钱）。57/80 曾是幻影。
        if timeline is not None and not _held_eod(timeline, rec["symbol"], rec["date"]):
            rec["phantom"] = True
        out.append(rec)
    return out


def _csv_for(code):
    """优先 stock_data（无前缀），兜底 universe lake（sh/sz/bj 前缀）。返回 (path, kind) 或 None。"""
    p = os.path.join(STOCK_DIR, f"{code}.csv")
    if os.path.exists(p):
        return p, "stock"
    for pre in ("sh", "sz", "bj"):
        p = os.path.join(LAKE_DIR, f"{pre}{code}.csv")
        if os.path.exists(p):
            return p, "lake"
    return None, None


def load_closes(code):
    """返回 {date: close} 与 {date: low}（升序）。"""
    path, kind = _csv_for(code)
    if not path:
        return None, None
    out_c, out_l = {}, {}
    try:
        with open(path, encoding="utf-8") as f:
            header = f.readline().strip().split(",")
            idx = {c: i for i, c in enumerate(header)}
            need = all(k in idx for k in ("date", "close"))
            if not need:
                return None, None
            has_low = "low" in idx
            for line in f:
                parts = line.strip().split(",")
                if len(parts) < len(header):
                    continue
                d = parts[idx["date"]][:10]
                try:
                    out_c[d] = float(parts[idx["close"]])
                    if has_low:
                        out_l[d] = float(parts[idx["low"]])
                except (ValueError, IndexError):
                    continue
    except Exception as e:
        print(f"⚠️ 读价失败 {code}: {e}")
        return None, None
    return out_c, out_l


def settle(tdays, timeline=None):
    """对台账未结算条目做 T+5 结算（价格齐才结，否则保持 pending）。

    v2（2026-11-29）：①空仓幻影过滤（phantom=true 不入账）②episode 归组
    （同股连续交易日拦截=同一经济事件，episode_first=true 的首日记录参与统计）。
    """
    ledger = {"meta": {"note": "tier1 择时卖出抑制台账（轨道4）；ret5/maxdd5 相对被拦日收盘；"
                       "v2: phantom 过滤 + episode 归组 + policy_cost 实现成本",
                       "horizon": HORIZON},
              "entries": []}
    if os.path.exists(LEDGER_PATH):
        try:
            old = json.load(open(LEDGER_PATH, encoding="utf-8"))
            ledger["entries"] = old.get("entries") or []
        except Exception:
            pass
    have = {(e.get("date"), e.get("symbol")): e for e in ledger["entries"]}
    sup = load_suppressed_sells(timeline)
    added = 0
    for rec in sup:
        key = (rec["date"], rec["symbol"])
        if key in have:
            continue
        if rec.get("phantom"):
            continue  # 空仓拦截：无真实反事实，不入账
        closes, lows = load_closes(rec["symbol"])
        cb = closes.get(rec["date"]) if closes else None
        if cb is None:  # 无价格数据（非 watchlist 或窗口外）→ 跳过不入账
            continue
        have[key] = {"date": rec["date"], "symbol": rec["symbol"], "name": rec.get("name") or "",
                     "orig_reason": rec.get("orig_reason") or "", "close_at_block": cb,
                     "settled": False}
        ledger["entries"].append(have[key])
        added += 1

    settled_n = 0
    for e in ledger["entries"]:
        if e.get("settled"):
            continue
        d0 = e["date"]
        if d0 not in tdays:
            continue
        i0 = tdays.index(d0)
        if len(tdays) - i0 - 1 < HORIZON:
            continue
        settle_date = tdays[i0 + HORIZON]
        closes, lows = load_closes(e["symbol"])
        if not closes or closes.get(settle_date) is None or closes.get(d0) is None:
            continue
        cb = closes[d0]
        e["settle_date"] = settle_date
        e["ret5"] = round(closes[settle_date] / cb - 1.0, 6)
        # 实现成本视角（2026-11-28 增补，与 T+5 冻结口径并列）：
        # 被拦卖出后仓位的实际离场 = 之后首笔 SELL 成交价；仍持有 → 最新收盘（未实现）。
        # cost = (被拦价 − 实际离场价)/被拦价，正 = 政策烧钱。修正 T+5 口径的
        # 「持有到 T+5」稻草人（实际组合有 030 防御层会提前离场，如巨化 11-17 30.67）。
        try:
            trades = json.load(open(os.path.join(WORKSPACE, "data", "portfolio_sim_trades.json"), encoding="utf-8"))
            tl = trades if isinstance(trades, list) else trades.get("trades") or []
            sells = [(x.get("date") or "", float(x.get("price") or 0)) for x in
                     sorted(tl, key=lambda x: x.get("date") or "")
                     if x.get("symbol") == e["symbol"] and (x.get("action") or x.get("side")) == "SELL"
                     and (x.get("date") or "") > d0]
            if sells:
                px, pd_ = sells[0][1], sells[0][0]
                realized = True
            else:
                px, pd_, realized = closes[settle_date], settle_date, False
            if cb > 0 and px > 0:
                e["actual_exit_price"] = px
                e["actual_exit_date"] = pd_
                e["realized"] = realized
                e["policy_cost"] = round((cb - px) / cb, 6)
        except Exception as ex:
            print(f"⚠️ [tier-sell] 实现成本计算失败 {e['symbol']}: {ex}")
        win = [closes[d] for d in tdays[i0:i0 + HORIZON + 1] if d in closes]
        if lows:  # 真实 low 口径（更诚实），缺 low 的日子退回 close
            win_low = [lows.get(d, closes[d]) for d in tdays[i0:i0 + HORIZON + 1] if d in closes]
        else:
            win_low = win
        if cb > 0 and win_low:
            e["maxdd5"] = round(min(win_low) / cb - 1.0, 6)
        e["settled"] = True
        settled_n += 1

    ledger["entries"] = ledger["entries"][-200:]
    _bak(LEDGER_PATH)
    tmp = LEDGER_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LEDGER_PATH)
    return {"total": len(ledger["entries"]), "added": added, "settled": settled_n,
            "pending": sum(1 for e in ledger["entries"] if not e.get("settled")),
            "_entries": ledger["entries"], "_ledger_obj": ledger}


def main():
    tdays = get_trading_days("2026-10-01") or []
    if not tdays:
        print("⚠️ [tier-sell] 交易日历不可得，跳过结算")
        return 0
    timeline = _position_timeline()
    st = settle(tdays, timeline)

    # ── 存量条目 phantom 回填 + episode 归组（v2 口径，幂等）──
    tpos = {d: i for i, d in enumerate(tdays)}
    ents = sorted(st.get("_entries") or [], key=lambda e: (e.get("symbol") or "", e.get("date") or ""))
    n_phantom = 0
    prev_sym, prev_idx = None, -10
    for e in ents:
        if not e.get("phantom"):
            e["phantom"] = not _held_eod(timeline, e.get("symbol"), e.get("date"))
        if e.get("phantom"):
            n_phantom += 1
            continue
        i = tpos.get(e.get("date"), 0)
        if e.get("symbol") != prev_sym or i - prev_idx > 1:
            e["episode"] = f"{e['symbol']}#{e['date']}"
            e["episode_first"] = True
        else:
            e["episode"] = f"{prev_sym}#{ep_start}" if False else None
            e["episode_first"] = False
            e["episode"] = None
        if e.get("episode_first"):
            prev_sym, prev_idx, ep_start = e.get("symbol"), i, e.get("date")
        else:
            prev_sym, prev_idx = e.get("symbol"), i

    # 原子写回（.bak 先行）
    _bak(LEDGER_PATH)
    tmp = LEDGER_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st.get("_ledger_obj") or {"entries": ents}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LEDGER_PATH)

    valid = [e for e in ents if not e.get("phantom")]
    eps = [e for e in valid if e.get("episode_first")]
    n_phantom = sum(1 for e in ents if e.get("phantom"))
    print(f"📊 [tier-sell v2] 台账 {len(ents)} 条 | 有效 {len(valid)} | 幻影标记 {n_phantom} | 独立事件 {len(eps)}")
    if eps:
        m_t5 = float(np.median([e["ret5"] for e in eps if e.get("ret5") is not None])) if any(e.get("ret5") is not None for e in eps) else None
        pcs = [e["policy_cost"] for e in eps if e.get("policy_cost") is not None]
        m_pc = float(np.median(pcs)) if pcs else None
        t5_s = f"{m_t5:+.2%}" if m_t5 is not None else "—"
        pc_s = f"{m_pc:+.2%}" if m_pc is not None else "—"
        print(f"   冻结口径 T+5（episode 首拦 median）: {t5_s} | 实现成本（被拦价 vs 实际离场）: {pc_s}")
        print(f"   （双指标均为正 = tier1 拦截在烧钱；负 = 省钱。正式裁决按日聚类 CI，见 DECISION_CALENDAR 轨道 4）")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # report-only：链尾安全
        print(f"⚠️ [tier-sell] 非致命异常（不影响主链）: {e}")
        sys.exit(0)
