#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""反思落盘：11-20 的「高风险防御 30% 减仓」卖出意向为僵尸 PENDING，已被今日快照撤销。

背景：11-20 next_day_sim 中 high_risk_defense=True 打出三条减仓意向，但 11-21/11-23
两轮 next_day_sim 均为「否」（健康度 5/10、修复期、震荡筑底），且今日 07:0x 我逐个股票
读 arbitration 时发现 2026-11-23 arbitration 对这三只仍是 position_mult=0.3 减仓，
追查后确认它复用的是 11-20 落盘的旧 PENDING 意向，而非新口径产出。
已于 06:25 手工置 CANCELLED（.bak-2026-11-23 留底）。

## 教训（三层防线）
1. 文档：跑 arbitration / 生成次日计划前，**必须先校验 intents 文件的「口径日期」**，
   凡次日 sim 的 regime/defense 状态与意向创建日不一致，一律先撤销再重算；
   不能只看 status==PENDING。
2. 门禁：`scripts/intent_stale_guard.py`（待建）—— 扫描 trade_intents/ 下所有 PENDING，
   比对当日 next_day_sim 的 high_risk_defense / 口径版本，不一致 → exit 1。
3. 流水线：接入 universal_preflight 或 daily 06:00 前一步。
