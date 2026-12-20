#!/usr/bin/env python3
"""模型性能周度复盘（对 data/model_perf/*.json 做 7 日滚动聚合）。

输出每个模型一周内的成功/失败/成功率 + 上游真实失败，给出去留建议。
纯只读聚合，不改任何配置。
"""
import os
import sys
import json
import glob
from datetime import date, timedelta
from collections import defaultdict

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from analysis.safe_write import backup_atomic_write, backup_atomic_write_text

PERF_DIR = os.path.join(WORKSPACE, "data", "model_perf")
OUT_MD = os.path.join(WORKSPACE, "analysis", "dashboards", "model_perf_weekly_review.md")


def load_last_n_days(n=7):
    files = sorted(glob.glob(os.path.join(PERF_DIR, "20*.json")))
    return files[-n:]


def aggregate(files):
    models = defaultdict(lambda: {"success": 0, "fail": 0, "days": 0})
    upstream = defaultdict(int)
    tot_success = tot_fail = tot_dec = 0
    per_day = []
    for fp in files:
        try:
            d = json.load(open(fp))
        except Exception as e:
            print(f"WARN 跳过损坏文件 {fp}: {e}", file=sys.stderr)
            continue
        day = d.get("date", os.path.basename(fp)[:10])
        day_s = day_f = 0
        for st in d.get("stats", []):
            ms = st.get("model_stats", {}) or {}
            for m, v in ms.items():
                models[m]["success"] += int(v.get("success", 0) or 0)
                models[m]["fail"] += int(v.get("fail", 0) or 0)
            day_s += int(st.get("success", 0) or 0)
            day_f += int(st.get("fail", 0) or 0)
            for k, c in (st.get("upstream_failures", {}) or {}).items():
                upstream[k] += int(c or 0)
        for m in models:
            models[m]["days"] += 1
        tot_success += day_s
        tot_fail += day_f
        tot_dec += day_s + day_f
        rate = (day_s / (day_s + day_f) * 100) if (day_s + day_f) else 0
        per_day.append((day, day_s, day_f, round(rate, 1)))
    return models, upstream, (tot_success, tot_fail, tot_dec), per_day


def recommend(m, v):
    s, f = v["success"], v["fail"]
    tot = s + f
    if tot == 0:
        return "⚪ 无样本"
    rate = s / tot * 100
    if rate >= 98 and s >= 5:
        return "🟢 可靠（建议前段）"
    if rate >= 85:
        return "🟡 可用"
    if rate >= 50:
        return "🟠 不稳（建议观察/降级）"
    return "🔴 坏（建议移出链）"


def main():
    files = load_last_n_days(7)
    if not files:
        print("无 model_perf 数据", file=sys.stderr)
        return
    models, upstream, (ts, tf, td), per_day = aggregate(files)

    lines = []
    lines.append(f"# 模型性能周度复盘（近 {len(files)} 天）\n")
    lines.append(f"数据范围：{per_day[0][0]} ~ {per_day[-1][0]}\n")
    lines.append(f"决策总量：{td}（成功 {ts} / 失败 {tf}，整体成功率 {(ts/td*100 if td else 0):.1f}%）\n")

    lines.append("\n## 逐日\n")
    lines.append("| 日期 | 成功 | 失败 | 成功率 |")
    lines.append("|---|---|---|---|")
    for day, s, f, r in per_day:
        lines.append(f"| {day} | {s} | {f} | {r}% |")

    lines.append("\n## 模型维度（周聚合）\n")
    lines.append("| 模型 | 成功 | 失败 | 成功率 | 建议 |")
    lines.append("|---|---|---|---|---|")
    ranked = sorted(models.items(), key=lambda kv: (kv[1]["success"] + kv[1]["fail"]), reverse=True)
    for m, v in ranked:
        tot = v["success"] + v["fail"]
        rate = (v["success"] / tot * 100) if tot else 0
        lines.append(f"| {m} | {v['success']} | {v['fail']} | {rate:.1f}% | {recommend(m, v)} |")

    lines.append("\n## 上游真实失败（含被兜底吸收，按次数）\n")
    lines.append("| 上游|原因 | 次数 |")
    lines.append("|---|---|---|")
    for k, c in sorted(upstream.items(), key=lambda kv: kv[1], reverse=True)[:20]:
        parts = k.split("|")
        lines.append(f"| {parts[0]} | {parts[1] if len(parts) > 1 else ''} | {c} |")

    lines.append("\n## 建议（人工拍板，脚本不自动改链）\n")
    bad = [m for m, v in models.items() if (v["success"] + v["fail"]) >= 5 and v["success"] / (v["success"] + v["fail"]) < 0.5]
    if bad:
        lines.append(f"- 🔴 劣化需处理：{', '.join(bad)}")
    top_up = [k for k, c in sorted(upstream.items(), key=lambda kv: kv[1], reverse=True)[:3]]
    if top_up:
        lines.append(f"- ⚠️ 上游失败 TOP3：{', '.join(top_up)}")
    lines.append("- 链顺序调整须人工 /approve 后执行（本脚本只读）")

    md = "\n".join(lines)
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    backup_atomic_write_text(OUT_MD, md)
    print(md)
    print(f"\n已落盘: {OUT_MD}")


if __name__ == "__main__":
    main()
