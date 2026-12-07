#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""logic_audit_board_render.py — 结构性修复工单看板「双源合并」渲染（2026-12-07）

背景（ERR-20261207-BoardClobberedBySingleWriter）：
    analysis/audit/structural_fix_tickets.md 有两个生产者，各自整文件覆盖：
      - analysis/error_attribution.py : write_tickets_board()  只渲染 pattern_class（SFT-*）工单
      - scripts/logic_audit_guard.py  : render_board()         只渲染 rc_signature（AUDIT/SFT-*）工单
    结果：谁后跑谁把对方那一半擦掉（5bc889e 提交的 SFT 看板，跑一次 logic_audit_guard
    就只剩 RC 签名那 6 条；反之亦然）。工单 JSON 是共享的、看板不是。

本脚本从共享 JSON（data/failure_cases/structural_fix_tickets.json）**一次读全量、分两段渲染**：
    §1 错误归因工单（EA，pattern_class）
    §2 逻辑审计工单（logic_audit_guard，rc_signature 且无 pattern_class）
两个生产者改为调用本渲染器，或者本脚本在两者之后跑一次兜底（幂等）。

用法:
    python3 scripts/logic_audit_board_render.py            # 渲染看板
    python3 scripts/logic_audit_board_render.py --check    # 只检查不写
"""
import json
import os
import sys
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
TICKETS_JSON = os.path.join(WORKSPACE, "data", "failure_cases", "structural_fix_tickets.json")
BOARD_MD = os.path.join(WORKSPACE, "analysis", "audit", "structural_fix_tickets.md")

STATUS_EMOJI = {"OPEN": "🟥", "IN_PROGRESS": "🟨", "CLOSED": "✅", "DONE": "✅"}


def load_tickets(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    t = d if isinstance(d, list) else d.get("tickets", [])
    return [x for x in t if isinstance(x, dict)]


def _short(s, n=60):
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1] + "…"


def render(tickets):
    ea = [t for t in tickets if t.get("pattern_class")]
    audit = [t for t in tickets if not t.get("pattern_class") and t.get("rc_signature")]
    other = [t for t in tickets if t not in ea and t not in audit]
    open_n = sum(1 for t in tickets if t.get("status") in ("OPEN", "IN_PROGRESS"))

    L = []
    L.append("# 🎫 结构性修复工单看板")
    L.append("")
    L.append(f"_更新: {datetime.now().strftime('%Y-%m-%d %H:%M')} | "
             f"共享源: `data/failure_cases/structural_fix_tickets.json` | "
             f"OPEN/进行中 {open_n} / 总 {len(tickets)}_")
    L.append("")
    L.append("> 本看板由 `scripts/logic_audit_board_render.py` 从共享 JSON 全量渲染。"
             "两个生产者（error_attribution / logic_audit_guard）各自只覆盖自己那一段会造成"
             "看板互相擦除，故产物以本渲染器为准。")
    L.append("")

    def sect(title, items, keyfn, idfn):
        L.append(f"## {title}（{len(items)}）")
        L.append("")
        if not items:
            L.append("_无_")
            L.append("")
            return
        for t in items:
            st = t.get("status", "?")
            emoji = STATUS_EMOJI.get(st, "⬜")
            L.append(f"- **{idfn(t)}** {emoji} `{st}` — {_short(keyfn(t), 80)}")
            facts = []
            if t.get("rc_count"):
                facts.append(f"RC {t['rc_count']}")
            if t.get("rc_90d"):
                facts.append(f"RC(90d) {t['rc_90d']}")
            if t.get("last_seen"):
                facts.append(f"最近 {str(t['last_seen'])[:16]}")
            if t.get("strategy"):
                facts.append(f"策略 {t['strategy']}")
            if t.get("primary_guard"):
                facts.append(f"守卫 {t['primary_guard']}")
            if t.get("target_close"):
                facts.append(f"目标关闭 {t['target_close']}")
            if facts:
                L.append("  - " + " | ".join(facts))
            note = t.get("fix_note") or t.get("note")
            if note:
                L.append(f"  - 备注: {_short(note, 160)}")
        L.append("")

    # §1 EA 侧（按 rc_90d 降序，缺失排后）
    ea_sorted = sorted(ea, key=lambda t: -(t.get("rc_90d") or t.get("rc_count") or 0))
    sect("§1 错误归因工单（EA，pattern_class）", ea_sorted,
         lambda t: f"{t.get('pattern_class')} / {t.get('strategy') or '-'} / {t.get('primary_guard') or '-'}",
         lambda t: t.get("ticket_id"))
    sect("§2 逻辑审计工单（rc_signature）", audit,
         lambda t: t.get("rc_signature"), lambda t: t.get("ticket_id"))
    if other:
        sect("§3 未归类工单", other,
             lambda t: t.get("pattern_class") or t.get("rc_signature") or "?",
             lambda t: t.get("ticket_id"))

    return "\n".join(L).rstrip() + "\n"


def main(argv):
    check = "--check" in argv
    tickets = load_tickets(TICKETS_JSON)
    content = render(tickets)
    if check:
        old = open(BOARD_MD, encoding="utf-8").read() if os.path.exists(BOARD_MD) else ""
        same = old.strip() == content.strip()
        print(f"{'OK' if same else 'DRIFT'}: {len(tickets)} 工单，"
              f"{'看板已同步' if same else '看板需重渲染'}")
        return 0 if same else 1
    os.makedirs(os.path.dirname(BOARD_MD), exist_ok=True)
    with open(BOARD_MD, "w", encoding="utf-8") as f:
        f.write(content)
    ea = sum(1 for t in tickets if t.get("pattern_class"))
    au = sum(1 for t in tickets if not t.get("pattern_class") and t.get("rc_signature"))
    print(f"✅ 看板已渲染: {BOARD_MD}（EA {ea} + 审计 {au} = {len(tickets)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
