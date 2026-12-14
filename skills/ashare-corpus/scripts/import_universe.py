#!/usr/bin/env python3
"""把 L4/L3 盘前分析产出导入 corpus，使 corpus_tool.py search 可检索。

数据源（均为本地派生，T0）:
  - data/universe/l4_push_YYYY-MM-DD.json   (23 个历史文件, L4 盘前核验推送摘要)
  - data/universe/candidates_daily.json     (L3 当日候选, 当前 as_of 最新)
  - data/universe/daily_summary_YYYY-MM-DD.json (每日摘要)
  - data/universe/DECISION_CALENDAR.md      (决策日历)

用法: python3 skills/ashare-corpus/scripts/import_universe.py [--since 2026-11-10]
"""
import os, sys, json, glob, re

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"),
           os.path.join(WORKSPACE, "skills", "ashare-corpus", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from common import db, save_doc, now

UNIV_DIR = os.path.join(WORKSPACE, "data", "universe")


def fmt_l4_push(path):
    """l4_push_*.json -> markdown 文档体"""
    d = json.load(open(path, encoding="utf-8"))
    date = d.get("date", os.path.basename(path).replace("l4_push_", "").replace(".json", ""))
    sent_at = d.get("sent_at", "")
    ok = d.get("ok", False)
    cands = d.get("candidates", 0)
    lines = [
        f"# L4 盘前人工核验 {date}",
        "",
        f"- 日期: {date}",
        f"- 推送时间: {sent_at}",
        f"- 状态: {'✅ 成功' if ok else '❌ 失败'}",
        f"- 候选数: {cands}",
        "",
        "## 说明",
        "L4 盘前人工核验：基于 L3 当日候选池，人工核验后推送。",
        f"数据来源: data/universe/l4_push_{date}.json",
    ]
    return "\n".join(lines), date


def fmt_candidates(path):
    """candidates_daily.json -> markdown 文档体（L3 当日候选池）"""
    d = json.load(open(path, encoding="utf-8"))
    as_of = d.get("as_of", "")
    regime = d.get("regime", {})
    regime_name = regime.get("regime", "") if isinstance(regime, dict) else str(regime)
    sp5 = regime.get("sp5_20", 0) if isinstance(regime, dict) else 0
    vol_ratio = regime.get("vol_ratio", 0) if isinstance(regime, dict) else 0
    cands = d.get("candidates", [])

    lines = [
        f"# L3 候选池 {as_of}",
        "",
        f"- as_of: {as_of}",
        f"- 政权(regime): {regime_name}",
        f"- SP5_20: {sp5:.4f}" if isinstance(regime, dict) else "",
        f"- 量比(vol_ratio): {vol_ratio:.4f}" if isinstance(regime, dict) else "",
        f"- 候选数: {len(cands)}",
        "",
        "## 候选明细",
    ]
    for i, c in enumerate(cands[:30], 1):
        sym = c.get("symbol", "")
        name = c.get("name", "")
        score = c.get("total_score", 0)
        dims = c.get("dims", {})
        active = c.get("active_dims", [])
        close = c.get("close", 0)
        dims_str = ", ".join(f"{k}={v:.1f}" for k, v in dims.items() if isinstance(v, (int, float)))
        lines.append(f"{i}. **{name}({sym})** score={score:.2f} close={close} | 维度: {dims_str} | 激活: {', '.join(active)}")
    if len(cands) > 30:
        lines.append(f"... 共 {len(cands)} 只，此处列前 30")
    lines.append("")
    lines.append("## 口径说明")
    lines.append("valuation 缺席重分配；chip 数据已接入但按归因证据不参与打分（chip边际全负），筹码指标在 chip_display 字段/L4 推送展示。")
    return "\n".join(lines), as_of


def fmt_daily_summary(path):
    """daily_summary_*.json -> markdown 文档体"""
    d = json.load(open(path, encoding="utf-8"))
    date = os.path.basename(path).replace("daily_summary_", "").replace(".json", "")
    lines = [f"# 每日摘要 {date}", ""]
    for k, v in d.items():
        if isinstance(v, (int, float, str, bool)):
            lines.append(f"- {k}: {v}")
        elif isinstance(v, dict):
            lines.append(f"- {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
        elif isinstance(v, list):
            lines.append(f"- {k}: [{len(v)} 项] {json.dumps(v[:3], ensure_ascii=False)[:150]}")
    return "\n".join(lines), date


def fmt_decision_calendar(path):
    """DECISION_CALENDAR.md -> 直接读取为文档体"""
    text = open(path, encoding="utf-8").read()
    return text, ""


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-01", help="起始日期 YYYY-MM-DD")
    args = ap.parse_args()

    con = db()
    imported = []

    # 1. L4 push 历史文件
    l4_files = sorted(glob.glob(os.path.join(UNIV_DIR, "l4_push_*.json")))
    for f in l4_files:
        date = os.path.basename(f).replace("l4_push_", "").replace(".json", "")
        if date < args.since:
            continue
        body, d = fmt_l4_push(f)
        doc_id = f"universe:l4:{date}"
        save_doc(con, doc_id, "universe", f"L4 盘前核验 {date}", body,
                 ticker="", published_at=d, as_of=d,
                 source="universe_l4_push.py", source_level="derived", source_tier="T0")
        imported.append(doc_id)

    # 2. candidates_daily.json (当前最新)
    cand_path = os.path.join(UNIV_DIR, "candidates_daily.json")
    if os.path.exists(cand_path):
        body, as_of = fmt_candidates(cand_path)
        doc_id = f"universe:l3:{as_of}"
        save_doc(con, doc_id, "universe", f"L3 候选池 {as_of}", body,
                 ticker="", published_at=as_of, as_of=as_of,
                 source="universe_daily_runner.py", source_level="derived", source_tier="T0")
        imported.append(doc_id)

    # 3. daily_summary 历史
    ds_files = sorted(glob.glob(os.path.join(UNIV_DIR, "daily_summary_*.json")))
    for f in ds_files:
        date = os.path.basename(f).replace("daily_summary_", "").replace(".json", "")
        if date < args.since:
            continue
        body, d = fmt_daily_summary(f)
        doc_id = f"universe:summary:{date}"
        save_doc(con, doc_id, "universe", f"每日摘要 {date}", body,
                 ticker="", published_at=d, as_of=d,
                 source="universe_daily_runner.py", source_level="derived", source_tier="T0")
        imported.append(doc_id)

    # 4. DECISION_CALENDAR.md
    cal_path = os.path.join(UNIV_DIR, "DECISION_CALENDAR.md")
    if os.path.exists(cal_path):
        body, _ = fmt_decision_calendar(cal_path)
        doc_id = "universe:decision_calendar"
        save_doc(con, doc_id, "universe", "决策日历 DECISION_CALENDAR", body,
                 ticker="", published_at="", as_of="",
                 source="universe_config.py", source_level="derived", source_tier="T0")
        imported.append(doc_id)

    con.commit()
    con.close()

    print(f"✅ 导入完成: {len(imported)} 个文档")
    for i in imported:
        print(f"  - {i}")


if __name__ == "__main__":
    main()
