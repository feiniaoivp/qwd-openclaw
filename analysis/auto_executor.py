#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auto_executor.py — 信号→次日开盘 管道化执行器（2026-11-04 用户拍板方案 B）

设计（对应拍板原文「信号→次日开盘限价 + 影子双轨，同 bar 收盘前视退役」）：
- 信号日 T：run_portfolio_scan 门控链通过的可执行信号 → 写 PENDING 意向（**不成交**）
- 执行日 T+1（下一交易日）：扫描消费 PENDING → 以当日开盘价（K 线 open）成交，
  动态滑点照常、030 限额/三因素门控在执行日**再校验**（仓位与资金以 T+1 实况为准）
- 同 bar 收盘前视成交退役；回退开关：环境变量 AUTO_EXECUTOR=0 走 legacy 原路径
- 影子双轨不受影响：lowopen-shadow-capture(18:45) 与 19:41 执行审计照常独立运行

意向状态机（data/runtime/trade_intents/{信号日}_intents.json）：
  PENDING → FILLED_UNVERIFIED（引擎已按执行日开盘价生成成交并写入模拟盘，
             但成交仍须在 portfolio_sim_trades.json 回查确认 → verify_intents() 翻牌 FILLED。
             2026-12-07 教训：长电/科华两笔「计划意向」连续三日 0 成交，状态机却只看
             execute_trade 的返回值就写 FILLED/FILLED_UNVERIFIED，造成「意向说成交、台账无记录」。
             状态名必须诚实：未对账 ≠ 已成交。）
           → BLOCKED（执行日门控/dedup 拦截，留 reason）
           → CANCELLED（执行日仓位已不存在，空仓卖噪声）
           → EXPIRED（超龄 AUTO_EXEC_MAX_AGE 天，默认 5 日历日）
           → SUPERSEDED（同标的更新意向已接管）

幂等性：执行日同一标的二次消费被 check_dedup（D3 单日 1 笔硬限）拦截；
意向文件重跑同日仅覆盖同内容；回写前当日 .bak 防丢史。
"""
import os
import sys
import glob
import json
import re
import shutil
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
# 同时插入：工作区根 + analysis/（脚本模式自检样板，见 TOOLS.md）
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

INTENTS_DIR = os.path.join(WORKSPACE, "data", "runtime", "trade_intents")
REGIME_T1_PATH = os.path.join(WORKSPACE, "data", "runtime", "regime_t1_config.json")


def auto_executor_enabled() -> bool:
    """总开关：AUTO_EXECUTOR=0 一键回退 legacy 同 bar 收盘路径。"""
    return os.getenv("AUTO_EXECUTOR", "1").strip() != "0"


def _max_age_days() -> int:
    return int(os.getenv("AUTO_EXEC_MAX_AGE") or 5)


PLAN_CONFLICTS_DIR = os.path.join(WORKSPACE, "data", "runtime", "plan_conflicts")


def _record_plan_conflict(today_str: str, sym: str, name: str, action: str = "买入", price: float = None, intent_data: dict = None):
    """P2/P4（2026-12-05）：记录「计划拦截排队信号」冲突到持久日志，并包含价格快照。

    供每日报告 surfce 及事后拦截效能审计。写前 .bak。
    """
    if not today_str:
        return
    try:
        os.makedirs(PLAN_CONFLICTS_DIR, exist_ok=True)
        fp = os.path.join(PLAN_CONFLICTS_DIR, f"{today_str}.json")
        data = []
        if os.path.exists(fp):
            try:
                with open(fp, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = []
            if not os.path.exists(fp + ".bak"):
                try:
                    shutil.copy2(fp, fp + ".bak")
                except Exception:
                    pass
        
        entry = {
            "symbol": sym, 
            "name": name,
            "type": f"计划禁{'买' if action == '买入' else '卖'}拦截",
            "action": action,
            "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "intercept_price": price,           # P4: 拦截时的价格快照
            "intent_details": intent_data or {} # P4: 原始意向详情（如信号分、目标价）
        }
        data.append(entry)
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"⚠️ [auto-exec] 计划冲突记录失败: {e}")


def _load_plan_override_config() -> dict:
    """读取人工计划硬拦截配置（P3）。代码只读不写；缺失时用默认值。"""
    _default = {
        "buy_block_keywords": ["禁买", "预算 ¥0"],
        "sell_block_keywords": ["禁卖", "禁止卖出"],
        "exception_section": "例外授权",
        "exception_regex": r"[（(](\d{6})[)）]",
    }
    _fp = os.path.join(WORKSPACE, "data", "plan_override_config.json")
    if not os.path.exists(_fp):
        return _default
    try:
        with open(_fp, encoding="utf-8") as _f:
            _c = json.load(_f)
        _cfg = dict(_default)
        _cfg.update({k: _c[k] for k in _default if k in _c})
        return _cfg
    except (OSError, ValueError) as _e:
        print(f"⚠️ [auto-exec] 计划覆盖配置读取失败(用默认): {_e}")
        return _default


def _plan_blocks_signal(sym: str, today_str: str, action: str) -> bool:
    """P3（2026-12-05）：当日人工交易计划「禁买/禁卖」是否拦截该标的对应方向意向。

    默认自动执行；计划仅对硬拦截措辞生效。读 analysis/daily/{today}_trade_plan.md：
    若计划含禁买(买入)/禁卖(卖出)关键词且该标的不在「例外授权」段代码清单 → 拦截。
    例外解析只匹配「例外授权」段，避免误把持仓/风险预案段代码当例外放行。
    无计划文件或计划无对应禁词 → 放行（与现状一致）。
    """
    _cfg = _load_plan_override_config()
    _kw = _cfg["buy_block_keywords"] if action == "买入" else _cfg["sell_block_keywords"]
    plan = os.path.join(WORKSPACE, "analysis", "daily", f"{today_str}_trade_plan.md")
    if not os.path.exists(plan):
        return False
    try:
        with open(plan, encoding="utf-8") as f:
            content = f.read()
    except (OSError, IOError) as e:
        print(f"⚠️ [auto-exec] 交易计划读取失败 {plan}: {e}")
        return False
    if not any(k in content for k in _kw):
        return False
    # 例外授权段：从「例外授权」到下一个 ## 章节或文末
    _sec = _cfg["exception_section"]
    _rx = _cfg["exception_regex"]
    m = re.search(rf"{re.escape(_sec)}[^#]*(?=##|\Z)", content, re.S)
    if m:
        # 兼容括号/裸代码两种例外格式；alternation 两分支各有组，findall 返回元组，
        # 需 filter None 后取非空组（否则 set 里混入 '(002335)' 整串或空串 → 永不匹配 sym）
        raw = re.findall(_rx, m.group(0))
        exceptions = {next(g for g in tup if g) if isinstance(tup, tuple) else tup for tup in raw} if raw else set()
    else:
        exceptions = set()
    return sym not in exceptions


def _plan_blocks_buy(sym: str, today_str: str) -> bool:
    """兼容入口：计划禁买拦截（P0 语义）。"""
    return _plan_blocks_signal(sym, today_str, "买入")



def _parse_date(s):
    try:
        return datetime.strptime(str(s), "%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def _is_human_action_intent(intent: dict) -> bool:
    """今日文件里哪些条目该由消费腿接管（与当日信号流程解耦的人类判断动作）。

    2026-12-08：计划无条件动作 / 强制止损不依赖当日信号是否再触发，必须当天可消费。
    2026-12-09：ARB030_BUY（030 仲裁买入→T+1 意向桥，commit 878aab2）同样不由当日
    信号流程重排队 → 不入白名单则意向文件躺 PENDING 永不消费（12-09 实测
    3 笔 0/3 FILLED、audit 0 次 ARB030，同族缺口第二段：意向→消费未通）。
    """
    if not isinstance(intent, dict):
        return False
    if intent.get("plan_action") or intent.get("force_stop"):
        return True
    return intent.get("type") in ("STOP_LOSS", "PLAN_UNCONDITIONAL", "TAKE_PROFIT",
                                  "ARB030_BUY", "ARB030_REDUCE")


def load_pending_intents(today_str: str, include_today: bool = False) -> dict:
    """读取意向文件，返回 {sym: [entry, ...]}（按意向日升序）。

    entry = {"date": 意向日, "sym": 代码, "intent": dict, "path": 文件路径, "_mutated": False}
    默认只收 status==PENDING 且意向日 < today_str 的条目（今日/未来文件归主流程管理）。

    include_today=True（2026-12-08 新增）：额外纳入**今日文件**里的「人类判断动作」
    （plan_action / force_stop / STOP_LOSS / PLAN_UNCONDITIONAL / TAKE_PROFIT）。
    这类条目不由当日信号流程重排队，信号不触发就永远进不了 index →
    意向文件里躺着 PENDING 却 0 成交（12-08 实测 600584/002335 两条
    PLAN_UNCONDITIONAL 停摆）。普通当日排队信号仍由 run_portfolio_scan 的
    intents_buf 管理，不在此重复纳入。
    """
    index = {}
    if not os.path.isdir(INTENTS_DIR):
        return index
    today_dt = _parse_date(today_str)
    if today_dt is None:
        print(f"⚠️ [auto-exec] today_str 非法: {today_str}")
        return index
    for fp in sorted(glob.glob(os.path.join(INTENTS_DIR, "*_intents.json"))):
        idate = os.path.basename(fp).replace("_intents.json", "")
        d = _parse_date(idate)
        if d is None:
            continue
        _is_today = include_today and d == today_dt
        if d > today_dt or (d == today_dt and not _is_today):
            continue
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"⚠️ [auto-exec] 意向文件读取失败 {os.path.basename(fp)}: {e}")
            continue
        if not isinstance(data, dict):
            continue
        for sym, intent in data.items():
            if not isinstance(intent, dict) or intent.get("status") != "PENDING":
                continue
            if _is_today and not _is_human_action_intent(intent):
                continue
            index.setdefault(sym, []).append(
                {"date": idate, "sym": sym, "intent": intent, "path": fp, "_mutated": False}
            )
    for sym in index:
        index[sym].sort(key=lambda e: e["date"])
    return index


def _recheck_stale_engine_sell(intent: dict, today_signal_action) -> str:
    """Gap #1（2026-12-14 用户拍板）：执行隔日「引擎卖出」意向前的方向复核。

    背景：12-11 引擎生成的卖出意向按 T+1 落到 12-14 开盘成交，但 12-14 当日信号
    多数已翻转为持有/买入（600660 福耀=买入、600584长电/600346恒力/002156通富=持有）。
    执行器执行的是昨日意向、审计比的是今日裁决 → 9 笔被标「计划外卖出」。

    规则：仅拦截「引擎生成的普通卖出」；今日信号翻转为持有/买入则返回 cancel_reason
    （调用方置 CANCELLED 不成交）。**风控/人类判断动作豁免**——止损、止盈、
    计划无条件卖（force_stop / STOP_LOSS / TAKE_PROFIT / PLAN_UNCONDITIONAL /
    plan_action）跟随人的判断，不因引擎当日翻多而取消。

    返回：需取消时返回原因字符串；否则 None（正常成交）。
    """
    if (intent.get("action") or "") != "卖出":
        return None
    # 豁免：任何带风控/计划章或 type 的卖出都不拦截（人类判断优先于引擎当日观点）
    if (intent.get("force_stop")
            or intent.get("plan_action")
            or intent.get("type") in ("STOP_LOSS", "TAKE_PROFIT", "PLAN_UNCONDITIONAL")):
        return None
    act = (today_signal_action or "").strip()
    if not act:
        return None  # 无当日信号（数据缺失）→ fail-open，维持原成交链（不误杀）
    if ("买入" in act) or (act == "持有"):
        return f"今日信号翻转为「{act}」，撤销隔日引擎卖出（避免顺多信号卖出）"
    return None


def consume_pending_for_symbol(ctx: dict, sym: str, name: str, pos: dict,
                               df, today_str: str, audit_entry=None, strat=None,
                               today_signal_action=None):
    """消费该标的往日 PENDING 意向 → 以今日开盘价成交。

    返回 (action, msg)：action 为 BUY/SELL 时调用方累计 trade_count 并展示 msg；
    其余情况意向状态已在文件数据内变更（flush 统一回写）。

    today_signal_action：当日该标的原生策略信号动作（买入/卖出/持有/强烈买入…）。
    Gap #1（2026-12-14）：执行隔日「引擎卖出」前用当日信号复核，翻转为持有/买入则取消。
    """
    entries = ctx.get("pending_index", {}).get(sym) or []
    if not entries:
        return None, None

    # 数据新鲜度：必须拿到「今日」K 线才允许以今日开盘价成交（预跑/滞后数据 → 留待正式扫描）
    # 🔴 2026-11-15 修复：生产 df = 整数索引 + date 列（baostock 原始格式），旧实现
    # df.index[-1].strftime 对 int 索引必抛 AttributeError → 静默早退 → 消费腿全断
    # （11-06 起意向永远 PENDING、6 个交易日零成交；探针实锤 "'int' object has no
    # attribute 'strftime'"）。改为与 portfolio_core:1748 同款「date 列优先、
    # DatetimeIndex 兜底」提取；判定失败 fail-closed（不成交，留待后续或过期）。
    data_date = None
    if "date" in getattr(df, "columns", []):
        try:
            data_date = str(df["date"].iloc[-1])[:10]
        except Exception:
            data_date = None
    if data_date is None:
        try:
            idx_last = df.index[-1]
            data_date = idx_last.strftime("%Y-%m-%d") if hasattr(idx_last, "strftime") else None
        except Exception:
            data_date = None
    if not data_date:
        print(f"⚠️ [auto-exec] {name}({sym}) data_date 解析失败（date 列与索引均不可用），跳过消费")
        return None, None
    if str(data_date) < today_str:
        return None, None

    # 同标的多个待处理意向：最新接管，旧的废弃
    latest = entries[-1]
    for old in entries[:-1]:
        old["intent"]["status"] = "SUPERSEDED"
        old["intent"]["superseded_by"] = latest["date"]
        old["_mutated"] = True

    intent = latest["intent"]
    intent_date = latest["date"]
    d_today, d_intent = _parse_date(today_str), _parse_date(intent_date)
    age_days = (d_today - d_intent).days if (d_today and d_intent) else 9999
    max_age = int(ctx.get("max_age_days") or _max_age_days())
    # 🔴 2026-12-06：强制止损意向不受 TTL 约束（否则 _stop 排队后 T+N 过期 →
    # 「拦截永不成交、止损意图丢失」，比不拦更危险）。止损是风控终局动作，只有成交/仓位消失才终结。
    # 2026-12-07：计划无条件卖（PLAN_UNCONDITIONAL）同样豁免 TTL——人类判断不因延迟失效，
    # 否则「清仓」意向 5 天后静默过期 = 又一个「计划写了没人管」。
    _is_force_stop_intent = (bool(intent.get("force_stop"))
                             or intent.get("type") in ("STOP_LOSS", "PLAN_UNCONDITIONAL"))
    if intent.get("plan_action") and intent.get("action") == "卖出":
        _is_force_stop_intent = True
    if _is_force_stop_intent and intent.get("action") == "卖出":
        # 注意：这里不能要求 pos.get("position")——再武装路径依赖「持仓已空则已成交」
        # 来终止意向；若此处置 EXPIRED，止损会在次日开盘前凭空消失。
        intent["ttl_exempt"] = True
    elif age_days > max_age:
        intent["status"] = "EXPIRED"
        intent["expired_reason"] = f"意向 age={age_days}d > 上限 {max_age}d"
        latest["_mutated"] = True
        if audit_entry is not None:
            audit_entry["guards"]["auto_exec"] = f"EXPIRED(age={age_days}d)"
        print(f"📨→⏳ [auto-exec] {name}({sym}) 意向过期: {intent['expired_reason']}")
        return None, None

    # 今日开盘价
    try:
        open_price = float(df["open"].iloc[-1])
    except (TypeError, ValueError, KeyError) as e:
        print(f"⚠️ [auto-exec] {name}({sym}) 开盘价缺失: {e}")
        return None, None
    if not (open_price and open_price > 0):
        print(f"⚠️ [auto-exec] {name}({sym}) 开盘价异常: {open_price!r}")
        return None, None

    sig_close = float(intent.get("price") or 0)
    gap_pct = (open_price / sig_close - 1) if sig_close > 0 else None

    # 执行日仓位存在性（空仓卖噪声 / 仓位已被止盈等方式了结）
    if intent.get("action") == "卖出" and not pos.get("position"):
        intent["status"] = "CANCELLED"
        intent["cancel_reason"] = "执行日仓位已不存在"
        latest["_mutated"] = True
        if audit_entry is not None:
            audit_entry["guards"]["auto_exec"] = "CANCELLED(无持仓)"
        return None, None

    # Gap #1（2026-12-14）：隔日「引擎卖出」意向执行前用当日信号复核方向。
    # 今日信号已翻转为持有/买入 → 撤销该笔（避免执行器卖在今日已看多的标的上）。
    # 风控/计划类卖出豁免（止损/止盈/计划无条件），见 _recheck_stale_engine_sell。
    _stale_reason = _recheck_stale_engine_sell(intent, today_signal_action)
    if _stale_reason:
        intent["status"] = "CANCELLED"
        intent["cancel_reason"] = _stale_reason
        latest["_mutated"] = True
        if audit_entry is not None:
            audit_entry["guards"]["auto_exec"] = f"CANCELLED(信号翻转:{today_signal_action})"
        print(f"📨→⛔ [auto-exec] {name}({sym}) 意向取消: {_stale_reason}")
        return None, None

    # P0/P3（2026-12-05）：人工交易计划「禁买/禁卖」覆盖排队信号。
    # 背景：科华数据 12-01 买入在 11-30 排队，而当日交易计划「预算 ¥0 禁买」
    # 未能取消队列（executor 与计划零耦合）。此处消费前校验当日计划，
    # 命中「禁买(买入)/禁卖(卖出)」且标的不在例外授权段 → 意向 CANCELLED，不成交。
    # ⚠️ 关键风控：止损/止盈意向无视「禁卖」拦截，确保风控执行。
    _act_plan = intent.get("action") or ""
    _is_risk_exit = intent.get("type") in ("STOP_LOSS", "TAKE_PROFIT")
    if _act_plan in ("买入", "卖出") and not (_act_plan == "卖出" and _is_risk_exit) and _plan_blocks_signal(sym, today_str, _act_plan):
        intent["status"] = "CANCELLED"
        intent["cancel_reason"] = "人工交易计划禁%s（P0/P3 覆盖）" % ("买" if _act_plan == "买入" else "卖")
        latest["_mutated"] = True
        if audit_entry is not None:
            audit_entry["guards"]["auto_exec"] = f"CANCELLED(计划禁{_act_plan})"
        
        # P2/P4：冲突持久化，增加拦截快照（价格+意向详情）
        _record_plan_conflict(
            today_str, sym, name, _act_plan, 
            price=open_price, 
            intent_data=intent
        )
        print(f"📨→⛔ [auto-exec] {name}({sym}) 意向被人工计划禁{_act_plan}拦截")
        return None, None

    # 计划无条件动作（2026-12-07）：plan_intents.py 生成，带 plan_action 章。
    # 卖出侧走 force_stop 通道（跳过 fib 分批止盈，否则「减 200」会被截成 50%），
    # 但股数用计划指定值，不是全仓；用 plan_shares 覆盖，交由 execute_trade 的
    # partial_sell_shares 处理；计划未写股数 = 清仓。
    _is_plan_exit = bool(intent.get("plan_action")) and intent.get("action") == "卖出"
    if _is_plan_exit and pos.get("position"):
        _ps = intent.get("plan_shares")
        if _ps:
            # 计划指定股数 → 用 partial 通道，不走 force_stop 全仓口径
            intent.pop("force_stop", None)
            intent["type"] = "PLAN_UNCONDITIONAL"
            _is_force_stop_intent = False
        else:
            # 2026-12-07 修：计划未写股数 = 清仓，必须走全仓口径。
            # 否则 signal 只带 plan_action=True 而无 partial_sell_shares →
            # execute_trade 普通分支被 fib_targets 截成「斐波止盈 1.272 (50%)」只卖一半
            # （12-07 隔离回测实证：600570 清仓 → SELL 500 @21.82 斐波止盈，剩 500 股）。
            intent["force_stop"] = True
            _is_force_stop_intent = True

    gap_txt = f", gap {gap_pct:+.2%}" if gap_pct is not None else ""
    fill_signal = {
        "action": intent.get("action"),
        "price": open_price,
        "reason": f"{intent.get('reason', '')} | 次日开盘执行(信号日 {intent_date}{gap_txt})",
        "atr": intent.get("atr"),
        "atr_stop": intent.get("atr_stop"),
        "fib_tp": intent.get("fib_tp") or {},
        "key_indicators": intent.get("key_indicators", ""),
        "_symbol": sym,
        "name": name,
    }
    if _is_plan_exit:
        # 计划部分卖出：显式股数交给 execute_trade，绕过 fib 分批
        if intent.get("plan_shares"):
            fill_signal["partial_sell_shares"] = int(intent["plan_shares"])
        fill_signal["plan_action"] = True
    if _is_force_stop_intent:
        # 传递到 execute_trade：跳过斐波分批、全仓卖出、成交后复位 pos["_stop"]
        fill_signal["force_stop"] = True
        fill_signal["atr_stop"] = None  # 强制止损不走 ATR 分批口径

    # 执行日再校验：D3 单日 1 笔硬限等（与信号日门控解耦）
    if not ctx["check_dedup"](fill_signal, pos, today_str):
        intent["status"] = "BLOCKED"
        intent["block_reason"] = "执行日 dedup：该标的当日已有成交"
        latest["_mutated"] = True
        if audit_entry is not None:
            audit_entry["guards"]["auto_exec"] = "BLOCKED(dedup)"
        print(f"📨→⛔ [auto-exec] {name}({sym}) 意向未成交: {intent['block_reason']}")
        return None, None

    # 政权权重仓位调整（2026-11-08 任务1）：desired_positions 单票上限按政权缩放。
    # 优先级：意向上的信号日政权章 > ctx.regime_t1_day（T 日落盘 day 兜底）> 无（fail-open 原样）
    # 每个标的独立缩放：基于原始 position_plan（ctx 不被修改，避免多标的链式缩放）
    _base_plan = ctx.get("position_plan") or {}
    _plan = dict(_base_plan)  # 浅拷贝，避免污染原计划
    _intent_regime = intent.get("regime")
    if isinstance(_intent_regime, dict) and _intent_regime.get("max_position_pct"):
        _regime_cfg, _regime_src = _intent_regime, "intent"
    else:
        _day_regime = ctx.get("regime_t1_day")
        if isinstance(_day_regime, dict) and _day_regime.get("max_position_pct"):
            _regime_cfg, _regime_src = _day_regime, "day"
        else:
            _regime_cfg, _regime_src = None, None
    if _regime_cfg:
        _plan = apply_regime_to_position_plan(_plan, _regime_cfg)
        if audit_entry is not None:
            audit_entry["guards"]["regime_sizing"] = (
                f"{_regime_cfg.get('regime')} mpp={_regime_cfg.get('max_position_pct')} "
                f"ratio={_plan.get('regime_sizing_ratio')} src={_regime_src}")
    action, msg = ctx["execute_trade"](pos, fill_signal, today_str,
                                       strategy=strat or intent.get("strategy"),
                                       position_plan=_plan)
    if action in ("BUY", "SELL"):
        intent["status"] = "FILLED_UNVERIFIED"
        intent["fill"] = {"date": today_str, "price": open_price, "gap_pct": gap_pct,
                          "ts": datetime.now().isoformat()}
        latest["_mutated"] = True
        if audit_entry is not None:
            audit_entry["guards"]["auto_exec"] = (
                f"FILLED@open {open_price} (gap {gap_pct:+.2%})" if gap_pct is not None
                else f"FILLED@open {open_price}"
            )
        return action, msg

    intent["status"] = "BLOCKED"
    # 2026-12-20：执行器未成交时把同调用的 gate 链裁决回填进 block_reason
    # （此前 fallback 文案无信息量——300124 连续两次 BLOCKED 无法诊断；
    #   gate 裁决本就写在 audit_entry.guards，只需要带走）
    _g = (audit_entry or {}).get("guards") or {}
    _gsum = ",".join(f"{k}={v}" for k, v in _g.items() if v not in ("OK", "N/A"))
    intent["block_reason"] = str(msg or (f"执行器未成交; gates: {_gsum}" if _gsum else "执行器未成交（原因未知）"))[:200]
    latest["_mutated"] = True
    if audit_entry is not None:
        audit_entry["guards"]["auto_exec"] = f"BLOCKED({action or 'None'})"
    print(f"📨→⛔ [auto-exec] {name}({sym}) 意向未成交: {intent['block_reason']}")
    return None, None


def flush_intent_updates(pending_index: dict, visited_syms=None, today_str: str = None):
    """把消费/过期/取代后的意向状态回写原文件。

    - 每文件写前创建当日 .bak（同日仅一次），防重写丢史（backup 铁律）
    - 未被本扫描遍历的标的：仅做超龄 EXPIRE，避免幽灵 PENDING 永挂
    """
    visited = visited_syms or set()
    by_path = {}
    for sym, entries in pending_index.items():
        if sym not in visited and today_str:
            d_today = _parse_date(today_str)
            for e in entries:
                if e["intent"].get("status") != "PENDING":
                    continue
                d_i = _parse_date(e["date"])
                age = (d_today - d_i).days if (d_today and d_i) else 9999
                if age > _max_age_days():
                    e["intent"]["status"] = "EXPIRED"
                    e["intent"]["expired_reason"] = f"未被扫描遍历且 age={age}d"
                    e["_mutated"] = True
        for e in entries:
            if e.get("_mutated"):
                by_path.setdefault(e["path"], []).append(e)

    for fp, entries in by_path.items():
        if not entries:
            continue
        bak = f"{fp}.bak-{today_str}" if today_str else f"{fp}.bak"
        if not os.path.exists(bak):
            try:
                shutil.copy2(fp, bak)
            except Exception as e:
                print(f"⚠️ [auto-exec] 意向备份失败 {fp}: {e}")
                continue
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
            for e in entries:
                data[e["sym"]] = e["intent"]
            with open(fp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            n = len(entries)
            print(f"📨 [auto-exec] 意向回写 {os.path.basename(fp)}: {n} 条状态更新")
        except Exception as e:
            print(f"⚠️ [auto-exec] 意向回写失败 {fp}: {e}")


def verify_intents(date_str: str = None, intents_dir: str = None,
                   trades_path: str = None, write: bool = True) -> dict:
    """FILLED_UNVERIFIED 对账：只有模拟盘台账里找得到同标的同日成交，才翻牌 FILLED。

    2026-12-07 教训（长电/科华「计划意向」连续三日 0 成交）：意向状态机原先只看
    execute_trade 返回语串就写 FILLED，成交是否真的落到 portfolio_sim_trades.json
    从未被回查 —— 意向层的「已成交」是一句自证。本函数把自证改成他证：

      - 台账有同日同标的成交（action 同向）→ FILLED，fill.rest 补齐真实成交价/股数
      - 台账没有 → 保持 FILLED_UNVERIFIED，并记 `verify_note`（不静默、不丢单）
      - 回查窗口：意向文件日期 ≤ 执行日；同一文件所有 FILLED_UNVERIFIED 一起核

    返回 {checked, promoted, unverified}；write=False 只读演练。
    """
    intents_dir = intents_dir or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data", "runtime", "trade_intents")
    trades_path = trades_path or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data", "portfolio_sim_trades.json")
    out = {"checked": 0, "promoted": [], "unverified": []}

    trades = []
    if os.path.exists(trades_path):
        try:
            with open(trades_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            trades = raw if isinstance(raw, list) else (raw.get("trades") or [])
        except (OSError, ValueError) as e:
            print(f"⚠️ [verify-intents] 台账读取失败 {trades_path}: {e}")
            return out
    idx = {}
    for t in trades:
        if not isinstance(t, dict):
            continue
        s = str(t.get("symbol") or t.get("code") or "").strip()
        s = "".join(ch for ch in s if ch.isdigit())[-6:]
        if not s:
            continue
        idx.setdefault((s, str(t.get("date") or "")[:10]), []).append(t)

    names = [f for f in sorted(os.listdir(intents_dir))
             if f.endswith("_intents.json") and not f.startswith(".")
             and (date_str is None or f.startswith(date_str))]
    for fn in names:
        fp = os.path.join(intents_dir, fn)
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            print(f"⚠️ [verify-intents] 意向文件读取失败 {fn}: {e}")
            continue
        if not isinstance(data, dict):
            continue
        changed = []
        for sym, it in data.items():
            if not isinstance(it, dict) or it.get("status") != "FILLED_UNVERIFIED":
                continue
            out["checked"] += 1
            fd = str((it.get("fill") or {}).get("date") or "")[:10]
            want_buy = it.get("action") == "买入"
            hit = None
            for t in idx.get((str(sym)[-6:], fd), []):
                ta = str(t.get("action") or t.get("type") or "").upper()
                if (want_buy and "BUY" in ta) or (not want_buy and "SELL" in ta):
                    hit = t
                    break
            if hit:
                it["status"] = "FILLED"
                it.setdefault("fill", {})["verified"] = {
                    "price": hit.get("price"), "shares": hit.get("shares"),
                    "ts": hit.get("ts") or hit.get("time")}
                out["promoted"].append(sym)
            else:
                it["verify_note"] = f"{fd} 模拟盘台账无同标的同向成交"
                out["unverified"].append(sym)
            changed.append(sym)
        if changed and write:
            bak = f"{fp}.bak-verify"
            try:
                shutil.copy2(fp, bak)
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
            except OSError as e:
                print(f"⚠️ [verify-intents] 回写失败 {fn}: {e}")
    return out


def build_pending_intent(name: str, signal: dict, pos: dict, strat, now_iso: str,
                         regime_t1: dict = None) -> dict:
    """信号日排队：由 run_portfolio_scan 的门控后信号构建 PENDING 意向（字段向后兼容扩充）。

    regime_t1（2026-11-08 任务1）：信号日 T 收盘生成的 T+1 政权配置 → 盖章到意向，
    T+1 开盘成交时 consume_pending_for_symbol 按其调整单票仓位上限。
    """
    intent = {
        "name": name,
        "action": signal["action"],
        "reason": signal["reason"],
        "price": signal["price"],
        "bucket": pos.get("bucket", "satellite"),
        "strategy": strat,
        "atr": signal.get("atr"),
        "atr_stop": signal.get("atr_stop"),
        "fib_tp": signal.get("fib_tp") or {},
        "created_at": now_iso,
        "status": "PENDING",
    }
    if signal.get("force_stop"):
        # 2026-12-06：强制止损意向打章（消费侧据此豁免 TTL / 人工计划禁卖，并全仓卖出）
        intent["force_stop"] = True
        intent["type"] = "STOP_LOSS"
    if isinstance(regime_t1, dict) and regime_t1.get("regime"):
        intent["regime"] = {
            "name": regime_t1.get("regime"),
            "signal_date": regime_t1.get("signal_date"),
            "max_position_pct": regime_t1.get("max_position_pct"),
            "stop_loss_pct": regime_t1.get("stop_loss_pct"),
            "take_profit_pct": regime_t1.get("take_profit_pct"),
            "position_sizing": regime_t1.get("position_sizing"),
            "factor_weights": regime_t1.get("factor_weights") or {},
        }
    return intent


# ═════════════════════════════════════════════════════════════
# 政权分配器接入（2026-11-08 任务1）：T 日收盘 → T+1 政权权重配置
# 数据流：run_portfolio_scan（T 日收盘扫描）→ prepare_regime_t1（调
# regime_allocator.generate_next_day_config）→ a) 落盘 REGIME_T1_PATH 供
# T+1 day 级兜底；b) 精简章随 PENDING 意向落库；T+1 开盘成交时
# consume_pending_for_symbol 按章调整单票仓位上限（fail-open 分级回退）。
# ═════════════════════════════════════════════════════════════

_BASELINE_MAX_POS_PCT = 0.10   # RiskGuard 基准单票上限（默认 10 万 / 初始资金 100 万）≈ 10%，政权缩放以此为 1.0
_REGIME_MIN_SYMS = 5           # 有效样本少于该数不生成配置（禁止缓存空值/小样本结论）
_REGIME_MIN_ROWS = 120         # 每只最少行数（覆盖 ma_60/ret_20/vol_60 特征回看窗口）


def _normalize_regime_df(df):
    """把扫描行情 DataFrame 归一成 regime_allocator 可消费形态（日期索引 + close/volume）。

    返回 None = 该样本不可用（调用方跳过）。
    """
    import pandas as pd
    if df is None or not isinstance(df, pd.DataFrame) or len(df) < _REGIME_MIN_ROWS:
        return None
    d = df
    if "date" in d.columns:
        try:
            d = d.set_index("date")
        except Exception as e:
            print(f"⚠️ [regime] date 列索引化失败（跳过该样本）: {e}")
            return None
    cols = {str(c).lower(): c for c in d.columns}
    if "close" not in cols or "volume" not in cols:
        return None
    out = pd.DataFrame({
        "close": pd.to_numeric(d[cols["close"]], errors="coerce"),
        "volume": pd.to_numeric(d[cols["volume"]], errors="coerce"),
    }).dropna()
    return out if len(out) >= _REGIME_MIN_ROWS else None


def build_regime_t1_config(dfs: dict, signal_date: str = None, method: str = "both") -> dict:
    """T 日收盘后：用当日全池 K 线生成 T+1 政权权重配置并落盘。

    - 数据不足（< _REGIME_MIN_SYMS 只有效样本）→ 返回 None 且**不写文件**（禁止缓存空值）
    - 落盘：原子写（tmp + os.replace）；同 signal_date 首次重写前留 .bak-{signal_date} 备份
    - fail-open：任何异常返回 None 并告警，不阻断扫描
    """
    valid = {}
    for sym, df in (dfs or {}).items():
        nd = _normalize_regime_df(df)
        if nd is not None:
            valid[sym] = nd
    if len(valid) < _REGIME_MIN_SYMS:
        print(f"⚠️ [regime] 有效样本不足 ({len(valid)}/{_REGIME_MIN_SYMS})，跳过 T+1 政权配置生成（不落盘）")
        return None
    try:
        from analysis.regime_allocator import generate_next_day_config
        cfg = generate_next_day_config(valid, method=method)
    except Exception as e:
        print(f"⚠️ [regime] generate_next_day_config 失败（fail-open）: {e}")
        return None
    if not isinstance(cfg, dict) or not cfg.get("regime"):
        print(f"⚠️ [regime] 政权配置输出异常（{type(cfg).__name__}），不落盘")
        return None
    cfg["signal_date"] = signal_date or datetime.now().strftime("%Y-%m-%d")
    cfg["generated_at"] = datetime.now().isoformat()
    cfg["n_symbols"] = len(valid)
    try:
        os.makedirs(os.path.dirname(REGIME_T1_PATH), exist_ok=True)
        bak = f"{REGIME_T1_PATH}.bak-{cfg['signal_date']}"
        if os.path.exists(REGIME_T1_PATH) and not os.path.exists(bak):
            shutil.copy2(REGIME_T1_PATH, bak)
        tmp = REGIME_T1_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2, default=str)
        os.replace(tmp, REGIME_T1_PATH)
        print(f"🌦️ [regime] T+1 政权配置已落盘: regime={cfg['regime']} "
              f"(signal_date={cfg['signal_date']}, {len(valid)} 只样本)")
    except Exception as e:
        print(f"⚠️ [regime] 政权配置落盘失败（本次内存中仍可用）: {e}")
    return cfg


def load_regime_t1_config(today_str: str = None) -> dict:
    """读取最近一份政权配置作为 T+1 day 级兜底。

    防未来函数：仅允许 signal_date 严格早于 today_str（当日/未来配置拒绝，当日意向
    用 prepare_regime_t1 的内存返回值，不走此文件）。
    """
    if not os.path.exists(REGIME_T1_PATH):
        return None
    try:
        with open(REGIME_T1_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"⚠️ [regime] 政权配置读取失败: {e}")
        return None
    if not isinstance(cfg, dict) or not cfg.get("regime"):
        return None
    sig = _parse_date(cfg.get("signal_date"))
    if sig is None:
        return None
    today = _parse_date(today_str) if today_str else None
    if today is not None and sig >= today:
        print(f"⚠️ [regime] 配置 signal_date={cfg.get('signal_date')} 不早于 today={today_str}，拒绝（防未来函数）")
        return None
    return cfg


def apply_regime_to_position_plan(position_plan: dict, regime_cfg: dict) -> dict:
    """用政权权重调整 T+1 仓位计划（desired_positions 单票上限缩放）。

    - 缩放比 = regime max_position_pct / 基准 0.10，夹在 [0.3, 1.5]（防极端政权打到 0/爆表）
    - regime_cfg 空/缺 max_position_pct → 返回原计划浅拷贝（fail-open，零调整）
    - 仅改已被 execute_trade 消费的键（single_stock_max_amount）+ 透出审计字段
      regime_name / regime_max_position_pct / regime_sizing_ratio
    """
    out = dict(position_plan or {})
    if not isinstance(regime_cfg, dict):
        return out
    try:
        mpp = float(regime_cfg.get("max_position_pct") or 0)
    except (TypeError, ValueError):
        mpp = 0.0
    if mpp <= 0:
        return out
    ratio = max(0.3, min(1.5, mpp / _BASELINE_MAX_POS_PCT))
    try:
        base_amt = float(out.get("single_stock_max_amount") or 100_000)
    except (TypeError, ValueError):
        base_amt = 100_000.0
    out["single_stock_max_amount"] = round(base_amt * ratio, 2)
    out["regime_name"] = regime_cfg.get("regime")
    out["regime_max_position_pct"] = mpp
    out["regime_sizing_ratio"] = round(ratio, 4)
    return out


def prepare_regime_t1(dfs: dict, signal_date: str = None, method: str = "both") -> dict:
    """run_portfolio_scan 意向创建前的单次入口：生成并落盘 T+1 政权配置，返回盖章用精简配置。

    返回 None = 生成失败/样本不足（调用方 fail-open：意向不盖政权章）。
    """
    cfg = build_regime_t1_config(dfs, signal_date=signal_date, method=method)
    if not cfg:
        return None
    return {
        "regime": cfg.get("regime"),
        "regime_probability": cfg.get("regime_probability"),
        "signal_date": cfg.get("signal_date"),
        "max_position_pct": cfg.get("max_position_pct"),
        "stop_loss_pct": cfg.get("stop_loss_pct"),
        "take_profit_pct": cfg.get("take_profit_pct"),
        "position_sizing": cfg.get("position_sizing"),
        "factor_weights": cfg.get("factor_weights") or {},
    }


if __name__ == "__main__":
    # 自检：不触任何生产文件（开关语义 + 状态机纯逻辑）
    os.environ["AUTO_EXECUTOR"] = "1"
    assert auto_executor_enabled() is True
    os.environ["AUTO_EXECUTOR"] = "0"
    assert auto_executor_enabled() is False
    os.environ["AUTO_EXECUTOR"] = "1"
    empty = load_pending_intents("1970-01-01")
    assert isinstance(empty, dict)
    # 2026-12-07: --verify 对账入口（不再只看 execute_trade 返回语就写 FILLED）
    import sys as _sys
    if "--verify" in _sys.argv:
        import argparse as _ap
        _p2 = _ap.ArgumentParser(description="意向对账：FILLED_UNVERIFIED → FILLED（须台账有实成交）")
        _p2.add_argument("--verify", action="store_true")
        _p2.add_argument("--date", help="仅核该日的意向文件（默认全部）")
        _p2.add_argument("--dry-run", action="store_true", help="只打印，不回写")
        _a = _p2.parse_args()
        _r = verify_intents(_a.date, write=not _a.dry_run)
        print(json.dumps(_r, ensure_ascii=False))
        raise SystemExit(0 if not _r["unverified"] else 2)
    # 政权仓位调整纯逻辑自检（2026-11-08 任务1，零生产接触）
    _p = apply_regime_to_position_plan({"single_stock_max_amount": 100_000}, None)
    assert _p == {"single_stock_max_amount": 100_000}
    _p = apply_regime_to_position_plan({"single_stock_max_amount": 100_000},
                                       {"regime": "trend_up", "max_position_pct": 0.12})
    assert abs(_p["single_stock_max_amount"] - 120_000) < 1e-6 and _p["regime_name"] == "trend_up"
    _p = apply_regime_to_position_plan({"single_stock_max_amount": 100_000},
                                       {"regime": "trend_down", "max_position_pct": 0.05})
    assert abs(_p["single_stock_max_amount"] - 50_000) < 1e-6
    _i = build_pending_intent("X", {"action": "买入", "reason": "r", "price": 1.0}, {}, "ema_cross",
                              "2026-01-01T00:00:00",
                              regime_t1={"regime": "sideways", "signal_date": "2026-01-01",
                                         "max_position_pct": 0.08, "factor_weights": {"A": 1.0}})
    assert _i["status"] == "PENDING" and _i["regime"]["name"] == "sideways"
    print("✅ auto_executor 自检通过（开关/加载接口/政权仓位调整，零生产接触）")
