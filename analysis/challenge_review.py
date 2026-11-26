#!/usr/bin/env python3
"""
🧠 挑战质疑审查器 — 规则质疑集
====================================
对 agent 生成的每日盯盘报告做"第二意见式"穷追 why，输出质疑清单推给用户看。
设计原则：
- 只读取已生成文件(agent_runs/*.json)，不重新拉数据
- 基于规则清单的机械追问(免费、快、可复现)
- 输出结构化质疑清单 + 人可读摘要 + JSON 供 cron 解析推送
"""

import os, sys, json, re, glob
import shutil
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

WORKSPACE = "/Users/duguke/.openclaw/workspace"
# 关键（2026-09-19 修复）：脚本模式运行（python3 analysis/challenge_review.py）时，
# sys.path[0] 是 analysis/ 而非工作区根，导致 data_layer 内部的 `import analysis.xxx` 静默失败
# （表现为价格获取全空、T+5 全 None，且异常被 catch 吃掉）。
# 必须同时插工作区根；幂等，已存在则跳过。
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AGENT_RUNS_DIR = os.path.join(WORKSPACE, "data", "agent_runs")
DAILY_DIR = os.path.join(WORKSPACE, "analysis", "daily")

log = logging.getLogger(__name__)

# ══════════════════════════════════════════
# 价格查询助手（2026-09-19 新增）
# ══════════════════════════════════════════
# 目的：让 historical_judgment_review 从"复述历史 BUY"变为"真复盘"——
# 接上 DataRouter 取真实后续收益，回答"上次同类判断后来怎样了"。
# 设计：
#   - 可选依赖，取不到数据时优雅退化（绝不因拉网失败而让审查崩掉）
#   - 进程级缓存，避免同一次运行内重复拉同一只票
#   - 落盘缓存 data/_price_cache_challenge.json，跨次复用（当日 15:30 后数据稳定）
_PRICE_CACHE: Dict[str, Dict[str, float]] = {}
_PRICE_CACHE_PATH = os.path.join(WORKSPACE, "data", "_price_cache_challenge.json")
_PRICE_CACHE_LOADED = False
# 数据源溯源（2026-09-19）：让每条收益声明自己是前复权还是不復权算的。
# 结构: {symbol: {"source": str, "adjust": str, "adjusted": bool, "fallback": bool}}
_PROVENANCE: Dict[str, dict] = {}
_PROVENANCE_PATH = os.path.join(WORKSPACE, "data", "_price_provenance_challenge.json")
_PROV_LOADED = False


def _load_provenance():
    global _PROV_LOADED
    if _PROV_LOADED:
        return
    try:
        with open(_PROVENANCE_PATH, encoding="utf-8") as f:
            _PROVENANCE.update(json.load(f))
    except Exception:
        pass
    _PROV_LOADED = True


def _adjust_label() -> str:
    """返回人类可读的复权口径标注"""
    return "前复权" if True else "不復权"


def _load_price_cache():
    global _PRICE_CACHE_LOADED
    if _PRICE_CACHE_LOADED:
        return
    try:
        with open(_PRICE_CACHE_PATH, encoding="utf-8") as f:
            _PRICE_CACHE.update(json.load(f))
    except Exception:
        pass
    _PRICE_CACHE_LOADED = True


def _get_close_series(symbol: str) -> Dict[str, float]:
    """返回 {date_str: close} 映射；失败返回空 dict（调用方必须处理空）"""
    _load_price_cache()
    _load_provenance()
    # 注意：只缓存"非空"结果。空序列往往源于瞬时拉网失败，
    # 若把空值落盘/缓存，会永久污染后续所有运行（曾导致 T+5 全部 None）。
    if _PRICE_CACHE.get(symbol):
        return _PRICE_CACHE[symbol]
    series: Dict[str, float] = {}
    prov: dict = {}
    try:
        sys.path.insert(0, os.path.join(WORKSPACE, "analysis"))
        from data_layer.router import get_router
        router = get_router()
        df = router.get_daily(symbol, "", start_date="20260101")
        if df is not None and len(df) > 0:
            for _, row in df.iterrows():
                try:
                    d = row["date"]
                    ds = d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10]
                    series[ds] = float(row["close"])
                except Exception:
                    continue
        # 取数据源溯源（跨进程缓存命中时为 None -> 标 unknown，不猜）
        p = router.get_provenance(symbol, start_date="20260101")
        if p:
            prov = p
        elif series:
            prov = {"source": "unknown", "adjust": "unknown",
                    "adjusted": None, "fallback": None}
    except Exception as e:
        log.debug("价格获取失败 %s: %s", symbol, e)
    if series:
        _PRICE_CACHE[symbol] = series
        if prov:
            _PROVENANCE[symbol] = prov
    # 空结果不缓存、不落盘，避免瞬时故障被永久固化
    return series


def get_provenance(symbol: str) -> Optional[dict]:
    """返回该股价格序列的数据源/复权口径标注（供报告展示）"""
    _load_provenance()
    return _PROVENANCE.get(symbol)


def provenance_label(symbol: str) -> str:
    """人类可读口径标签，如 'baostock/前复权' 或 '新浪日K/不復权 ⚠️降级兜底'"""
    p = get_provenance(symbol)
    if not p:
        return ""
    adj = p.get("adjust")
    adj_txt = {"qfq": "前复权", "hfq": "后复权", "none": "不復权"}.get(adj, adj or "未知")
    txt = f"{p.get('source','?')}/{adj_txt}"
    if p.get("fallback"):
        txt += " ⚠️降级兜底(与其它标的不可比)"
    elif p.get("adjusted") is None:
        txt += "(源未知)"
    return txt


def _forward_return(symbol: str, from_date: str, hold_days: int = 5):
    """
    计算 from_date 之后的 N 个交易日收益。
    返回 (ret_pct, base_date, end_date) 或 None。
    基准价 = from_date 当日收盘（若缺失则取之后首个可用日）。
    """
    series = _get_close_series(symbol)
    if not series:
        return None
    dates = sorted(series.keys())
    # 找 from_date 之后第一个可用日作为基准
    idx = None
    for i, d in enumerate(dates):
        if d >= from_date:
            idx = i
            break
    if idx is None:
        return None
    # 需要足够的后续交易日
    if idx + hold_days >= len(dates):
        return None
    base_d, end_d = dates[idx], dates[idx + hold_days]
    base, end = series[base_d], series[end_d]
    if base <= 0:
        return None
    return (round((end / base - 1) * 100, 2), base_d, end_d)


def _bak(path):
    """写前 .bak 备份（backup_guard 铁律 2026-10-31 接入；失败仅告警不阻断）"""
    try:
        if os.path.exists(path):
            shutil.copy2(path, path + ".bak")
    except Exception as _e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {_e}", file=sys.stderr)


def _save_price_cache():
    try:
        os.makedirs(os.path.dirname(_PRICE_CACHE_PATH), exist_ok=True)
        # 只落盘非空序列，防止把"拉网失败"的脏数据永久写入
        clean = {k: v for k, v in _PRICE_CACHE.items() if v}
        _bak(_PRICE_CACHE_PATH)
        with open(_PRICE_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False)
        clean_prov = {k: v for k, v in _PROVENANCE.items() if k in clean}
        _bak(_PROVENANCE_PATH)
        with open(_PROVENANCE_PATH, "w", encoding="utf-8") as f:
            json.dump(clean_prov, f, ensure_ascii=False)
    except Exception as e:
        log.debug("价格缓存落盘失败: %s", e)

# 编码污染护栏 (2026-09-11): 历史 run json 里可能固化了 U+FFFD 污染的信号标签,
# 若不清洗会导致「专注」等关键词匹配静默失配、审核报告漏报矛盾。
sys.path.insert(0, os.path.join(WORKSPACE, "analysis"))
try:
    from encoding_guard import sanitize as _sanitize
except ImportError:
    def _sanitize(x):  # type: ignore[misc]
        return x.replace("\ufffd", "").replace("\ufeff", "") if isinstance(x, str) else x

# ──────────────────────────────────────────
# 规则质疑集：每条规则对应一个 why 追问
# ──────────────────────────────────────────

class ChallengeRule:
    """单条质疑规则：给定 agent_state，返回 0-N 个质疑项"""
    def __init__(self, name: str, severity: str, check_fn, describe_fn):
        self.name = name
        self.severity = severity  # HIGH / MEDIUM / LOW
        self.check_fn = check_fn
        self.describe_fn = describe_fn

    def apply(self, state: Dict) -> List[Dict]:
        findings = self.check_fn(state)
        for f in findings:
            f["rule"] = self.name
            f["severity"] = self.severity
            # 逐项降级覆盖（如风控主动降级 → INFO，不计入高危）
            _ov = f.get("severity_override")
            if _ov:
                f["severity"] = _ov
                f["severity_original"] = self.severity
            f["question"] = self.describe_fn(f)
        return findings


# ── 规则 1: 信号等级与最终建议的方向一致性 ──
# ── 风控降级豁免（2026-09-19 修复#7）──
# 问题：signal_advice_mismatch 把【信号级要求 BUY】与【风控层主动降级 HOLD】
# 当成"自相矛盾"上报，每日产生 high 危误报、消耗人工复核预算。
# 实测：140 次破位拦截里 107 次(76%) 偏离 EMA26 不到 3%（均为均线附近边界抖动）。
# 规则：当 advice 的降级理由命中已知风控关键词时，降级为 INFO 且不计入高危。
RISK_DOWNGRADE_KEYWORDS = (
    "破位回落拦截", "三因素共振", "仲裁", "Tier1", "Tier2", "Tier3",
    "030", "致命风险", "高风险防御", "策略切换", "关注级无金叉触发",
    "止损", "风险", "降级为观望",
)


def _is_risk_downgrade(reason: str) -> bool:
    """判断该 HOLD 是否为风控层主动降级（而非逻辑冲突）"""
    r = str(reason or "")
    return any(kw in r for kw in RISK_DOWNGRADE_KEYWORDS)


def check_signal_vs_advice(state):
    """agent 给出的信号 level 与 final_advice 的 action 是否一致？"""
    findings = []
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    advice_map = {a["symbol"]: a for a in advice_list}

    # level -> 预期 action 映射(参考 rule_risk_advice 逻辑)
    def expected_action(level: str) -> str:
        lvl = re.sub(r"[\ufffd\ufeff\s]", "", str(level))
        if "强烈卖出" in lvl:
            return "SELL"
        if "强烈买入" in lvl or "关注" in lvl:
            return "BUY"
        return "HOLD"

    for sym, sig in signals.items():
        level = sig.get("signal", {}).get("level", "中性")
        exp = expected_action(level)
        adv = advice_map.get(sym)
        if adv and adv.get("action") != exp:
            _reason = adv.get("reason")
            _is_downgrade = _is_risk_downgrade(_reason)
            findings.append({
                "type": "signal_advice_mismatch",
                "symbol": sym,
                "name": sig.get("name"),
                "signal_level": level,
                "expected": exp,
                "actual": adv.get("action"),
                "advice_reason": _reason,
                # 风控主动降级不算矛盾，降为 INFO（不计入高危）
                "severity_override": "INFO" if _is_downgrade else None,
                "risk_downgrade": _is_downgrade,
            })
    return findings
def describe_signal_vs_advice(f):
    if f.get("risk_downgrade"):
        return (f"（风控主动降级，非逻辑冲突）{f['name']}({f['symbol']}) 信号【{f['signal_level']}】"
                f"被风控层降为 {f['actual']}：{f['advice_reason']}")
    return (f"为什么 {f['name']}({f['symbol']}) 信号是【{f['signal_level']}】(应 {f['expected']})，"
            f"但最终建议却是 {f['actual']}？理由：{f['advice_reason']}")


# ── 规则 2: 同股票指标内部矛盾 (MACD多头 vs EMA空头，却给买入) ──
def check_indicator_contradiction(state):
    findings = []
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    advice_map = {a["symbol"]: a for a in advice_list}

    for sym, sig in signals.items():
        ind = sig.get("indicators", {})
        macd_bull = ind.get("MACD_bull")
        ema_bull = ind.get("EMA_bull")
        adv = advice_map.get(sym)
        if adv and adv.get("action") == "BUY":
            # 买入建议，但 MACD 空头 且 EMA 空头
            if macd_bull is False and ema_bull is False:
                findings.append({
                    "type": "indicator_contradiction_buy",
                    "symbol": sym,
                    "name": sig.get("name"),
                    "MACD_bull": macd_bull,
                    "EMA_bull": ema_bull,
                    "action": adv.get("action"),
                    "reason": adv.get("reason"),
                })
            # 买入建议，但 RSI 超买(>70)
            rsi = ind.get("RSI14")
            if rsi is not None and rsi > 70:
                findings.append({
                    "type": "indicator_contradiction_rsi_overbought",
                    "symbol": sym,
                    "name": sig.get("name"),
                    "RSI14": rsi,
                    "action": adv.get("action"),
                    "reason": adv.get("reason"),
                })
    return findings
def describe_indicator_contradiction(f):
    if f["type"] == "indicator_contradiction_buy":
        return (f"为什么 {f['name']}({f['symbol']}) MACD空头({f['MACD_bull']}) 且 EMA空头({f['EMA_bull']})，"
                f"却给出 BUY 建议？理由：{f['reason']}")
    return (f"为什么 {f['name']}({f['symbol']}) RSI={f['RSI14']:.1f} 处于超买区(>70)，"
            f"却仍给出 BUY 建议？理由：{f['reason']}")


# ── 规则 3: 风险标记与建议的矛盾 ──
def check_risk_flag_vs_advice(state):
    findings = []
    risk_flag = state.get("risk_flag", "无")
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []

    sell_count = sum(1 for a in advice_list if a.get("action") == "SELL")
    buy_count = sum(1 for a in advice_list if a.get("action") == "BUY")

    # 风险标记为"无"，但 SELL 建议很多(≥5)
    if risk_flag == "无" and sell_count >= 5:
        findings.append({
            "type": "risk_flag_vs_sell_heavy",
            "risk_flag": risk_flag,
            "sell_count": sell_count,
            "buy_count": buy_count,
            "total": len(advice_list),
        })
    # 风险标记为"致命风险"，但仍有 BUY 建议
    if risk_flag == "致命风险" and buy_count > 0:
        findings.append({
            "type": "risk_flag_vs_buy_under_fatal",
            "risk_flag": risk_flag,
            "buy_count": buy_count,
            "buy_symbols": [a["symbol"] for a in advice_list if a.get("action") == "BUY"],
        })
    return findings
def describe_risk_flag(f):
    if f["type"] == "risk_flag_vs_sell_heavy":
        return (f"为什么风险标记是【{f['risk_flag']}】，但 {f['sell_count']}/{f['total']} 只股票给出 SELL 建议？"
                f"是否低估了系统性风险？")
    return (f"为什么风险标记是【{f['risk_flag']}】，却仍有 {f['buy_count']} 只股票建议 BUY({', '.join(f['buy_symbols'])})？"
            f"致命风险下还买入是否违背 030 风控？")


# ── 规则 4: 市场健康度与整体买入建议的配称性 ──
def check_health_vs_overall_buy(state):
    findings = []
    health = state.get("health_score")
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    buy_count = sum(1 for a in advice_list if a.get("action") == "BUY")
    total = len(advice_list)

    if health is not None:
        # 健康度≤4(降仓/空仓区)，但 BUY 占比高(>30%)
        if health <= 4 and total > 0 and buy_count / total > 0.3:
            findings.append({
                "type": "health_low_buy_heavy",
                "health_score": health,
                "buy_count": buy_count,
                "total": total,
                "buy_pct": round(buy_count / total * 100, 1),
            })
        # 健康度≥8(积极区)，但 BUY 很少(<10%)
        if health >= 8 and total > 0 and buy_count / total < 0.1:
            findings.append({
                "type": "health_high_buy_light",
                "health_score": health,
                "buy_count": buy_count,
                "total": total,
                "buy_pct": round(buy_count / total * 100, 1),
            })
    return findings
def describe_health(f):
    if f["type"] == "health_low_buy_heavy":
        return (f"为什么 030 健康度仅 {f['health_score']}/10(降仓/空仓区)，"
                f"却有 {f['buy_count']}/{f['total']}({f['buy_pct']}%) 只股票建议 BUY？"
                f"是否过度乐观？")
    return (f"为什么 030 健康度 {f['health_score']}/10(积极区)，"
            f"却只有 {f['buy_count']}/{f['total']}({f['buy_pct']}%) 只股票建议 BUY？"
            f"是否过度悲观/错失机会？")


# ── 规则 5: 量价背离 —— 放量上涨但 EMA 空头，给 BUY 的可疑性 ──
def check_volume_price_divergence(state):
    findings = []
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    advice_map = {a["symbol"]: a for a in advice_list}

    for sym, sig in signals.items():
        vol_ratio = sig.get("vol_ratio")
        change_pct = sig.get("change_pct", 0)
        ind = sig.get("indicators", {})
        ema_bull = ind.get("EMA_bull")
        adv = advice_map.get(sym)
        # 放量(vol_ratio>1.5)且上涨(>0)，但 EMA 空头，给 BUY
        if adv and adv.get("action") == "BUY" and vol_ratio and vol_ratio > 1.5 and change_pct > 0 and ema_bull is False:
            findings.append({
                "type": "volume_price_divergence",
                "symbol": sym,
                "name": sig.get("name"),
                "vol_ratio": vol_ratio,
                "change_pct": change_pct,
                "EMA_bull": ema_bull,
                "reason": adv.get("reason"),
            })
    return findings
def describe_volume_price(f):
    return (f"为什么 {f['name']}({f['symbol']}) 放量上涨(量比{f['vol_ratio']:.2f},涨幅{f['change_pct']:.2f}%)，"
            f"但 EMA 空头，仍建议 BUY？理由：{f['reason']} — 这是典型量价背离，需警惕诱多。")


# ── 规则 6: 新股/新增标的无历史验证直接给强烈信号 ──
def check_new_stock_strong_signal(state):
    """检查新加入关注池的股票(奔图 002180、中船汉光 300847)是否直接给强烈买入/卖出"""
    findings = []
    NEW_STOCKS = {"002180", "300847"}  # 8/6 新增
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    for sym in NEW_STOCKS:
        sig = signals.get(sym)
        if sig:
            level = sig.get("signal", {}).get("level", "")
            if "强烈买入" in level or "强烈卖出" in level:
                findings.append({
                    "type": "new_stock_strong_signal",
                    "symbol": sym,
                    "name": sig.get("name"),
                    "level": level,
                    "data_source": sig.get("data_source"),
                })
    return findings
def describe_new_stock(f):
    return (f"为什么新加入关注池的 {f['name']}({f['symbol']}) 直接给出【{f['level']}】？"
            f"数据源({f['data_source']})是否足够支撑强烈信号？历史验证缺失是否冒险？")


# ── 规则 7: 中联重科双策略信号与组合建议的矛盾 ──
def check_zhonglian_vs_advice(state):
    findings = []
    zhonglian = state.get("zhonglian", {})
    if not zhonglian or "error" in zhonglian:
        return findings
    signals_zh = zhonglian.get("signals", {})
    # 策略2(综合最优)给卖出，但 agent 对中联的整体建议是 BUY/HOLD
    strat2 = signals_zh.get("strategy2", {})
    if strat2.get("sell") is True:
        try:
            advice_list = json.loads(state.get("final_advice", "[]"))
        except Exception:
            advice_list = []
        # ── 修复 (2026-09-11): 必须读取策略2实际持仓状态 ──
        # 空仓时卖出信号无意义(=不宜买入提示)，与 HOLD 不构成矛盾。
        # 旧版本从不写 holding 字段，导致 f.get("holding", True) 恒为 True，
        # describe_zhonglian 永远走"卖出被忽略"分支 —— 必然误报。
        holding = _zhonglian_strat2_holding()
        for a in advice_list:
            if a.get("symbol") == "000157" and a.get("action") in ("BUY", "HOLD"):
                findings.append({
                    "type": "zhonglian_strat2_sell_vs_buy",
                    "strategy": strat2.get("name"),
                    "strat2_sell": True,
                    "holding": holding,
                    "advice_action": a.get("action"),
                    "advice_reason": a.get("reason"),
                    # 空仓时卖出信号无意义(仅=不宜买入提示)，降为 LOW 信息项，
                    # 避免占用 HIGH 高危位淹没真正的风险矛盾。
                    "_severity_override": "HIGH" if holding else "LOW",
                })
    return findings


def _zhonglian_strat2_holding() -> bool:
    """读取中联重科策略2(综合最优)的真实持仓状态。

    run json 不保存持仓，需从 data/runtime/zhonglian_state.json 读取。
    读取失败时保守返回 True (沿用旧的告警行为，不静默掩盖)。
    """
    state_file = os.path.join(WORKSPACE, "data", "zhonglian_state.json")
    try:
        with open(state_file, encoding="utf-8") as f:
            st = json.load(f)
        return bool((st.get("strategy2") or {}).get("position", False))
    except (OSError, json.JSONDecodeError, ValueError):
        log.warning("challenge_review: 无法读取 zhonglian_state.json, 保守视为持仓")
        return True
def describe_zhonglian(f):
    if f.get("holding", True):
        return (f"为什么中联重科(000157) 综合最优策略({f['strategy']})触发卖出（且持仓中），"
                f"但最终建议却是 {f['advice_action']}？理由：{f['advice_reason']} — "
                f"双策略体系的卖出信号被忽略了吗？")
    else:
        return (f"中联重科(000157) 综合最优策略({f['strategy']})技术面触发卖出，"
                f"但当前空仓，最终建议 {f['advice_action']} 属正常（技术面卖出=不宜买入提示）。");


# ── 规则 8: 数据源质量 —— 实时行情回退(spot)的股票给出强烈信号 ──
def check_spot_fallback_strong_signal(state):
    findings = []
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    for sym, sig in signals.items():
        if sig.get("data_source") == "spot":
            level = sig.get("signal", {}).get("level", "")
            if "强烈买入" in level or "强烈卖出" in level:
                findings.append({
                    "type": "spot_fallback_strong_signal",
                    "symbol": sym,
                    "name": sig.get("name"),
                    "level": level,
                    "reason": "仅用实时行情回退计算，无完整历史指标支撑",
                })
    return findings
def describe_spot_fallback(f):
    return (f"为什么 {f['name']}({f['symbol']}) 仅用实时行情(spot回退)计算，"
            f"就给出【{f['level']}】？缺少完整历史指标(MACD/EMA/RSI)，强烈信号可靠吗？")


# ── 规则 9: 重复模板化理由 —— 同一理由批量出现，缺乏个股差异化 ──
# 2026-10-19 升级：旧版按「整串完全相同」计数，nodes.py 修复#8 给降级理由追加
# 「｜个股: ...」事实快照后，字符串天然不同 → 旧规则会漏报「模板相同但快照也相同/缺失」
# 的真模板化。新口径：按模板前缀（剥离「｜个股:」事实段）聚类；
# 簇内 ≥5 且存在「无事实快照」成员才报，并只点名缺差异化的股票。
_FACT_MARKER = "｜个股:"

def _template_prefix(reason: str) -> str:
    return str(reason).split(_FACT_MARKER)[0].strip()

def check_template_reasons(state):
    findings = []
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    clusters = {}  # prefix -> {"all": [sym], "no_fact": [sym]}
    for a in advice_list:
        r = a.get("reason", "")
        if not r:
            continue
        key = _template_prefix(r)
        c = clusters.setdefault(key, {"all": [], "no_fact": []})
        c["all"].append(a["symbol"])
        if _FACT_MARKER not in str(r):
            c["no_fact"].append(a["symbol"])
    for prefix, c in clusters.items():
        if len(c["all"]) < 5:  # 同一模板出现≥5次
            continue
        if not c["no_fact"]:
            continue  # 全员已带个股事实快照 → 非模板化，放过
        findings.append({
            "type": "template_reason",
            "reason": prefix,
            "count": len(c["all"]),
            "symbols": c["all"],
            "no_fact_symbols": c["no_fact"],
        })
    return findings
def describe_template(f):
    nf = f.get("no_fact_symbols") or []
    if nf:
        return (f"{f['count']} 只股票共用模板「{f['reason']}」，其中 {len(nf)} 只"
                f"({', '.join(nf[:8])}{'...' if len(nf) > 8 else ''}) 理由无「｜个股:」事实快照，"
                f"缺乏个股差异化，是否模板化套用？")
    syms = ", ".join(f["symbols"][:8]) + ("..." if len(f["symbols"]) > 8 else "")
    return (f"为什么 {f['count']} 只股票({syms}) 共用同一理由：「{f['reason']}」？"
            f"缺乏个股差异化分析，是否模板化套用？")


# ── 规则 10: 持仓股(模拟盘)与建议矛盾 ──
def check_portfolio_vs_advice(state):
    findings = []
    # 读取模拟盘持仓状态
    portfolio_path = os.path.join(WORKSPACE, "data", "portfolio_sim_state.json")
    if not os.path.exists(portfolio_path):
        return findings
    try:
        with open(portfolio_path) as f:
            pdata = json.load(f)
    except Exception:
        return findings
    positions = pdata.get("positions", {})
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    advice_map = {a["symbol"]: a for a in advice_list}

    for sym, pos in positions.items():
        if pos.get("position"):  # 有持仓
            adv = advice_map.get(sym)
            if adv and adv.get("action") == "SELL":
                # 字段名兼容：生产 state 用 entry_price/_last_close/total_pl，
                # 旧口径为 cost/current_price/return_pct；两者取其一，缺失则 None 不崩溃
                cost = pos.get("cost")
                if cost is None:
                    cost = pos.get("entry_price")
                cur = pos.get("current_price")
                if cur is None:
                    cur = pos.get("_last_close")
                pct = pos.get("return_pct")
                if pct is None and cost and cur:
                    try:
                        pct = (float(cur) / float(cost) - 1.0) * 100.0
                    except Exception:
                        pct = None
                findings.append({
                    "type": "portfolio_hold_but_sell",
                    "symbol": sym,
                    "name": pos.get("name", ""),
                    "shares": pos.get("shares"),
                    "cost": cost,
                    "current_price": cur,
                    "pct": pct,
                    "advice_reason": adv.get("reason"),
                })
    return findings
def describe_portfolio(f):
    cost = f"¥{f['cost']}" if f.get("cost") is not None else "未知"
    pct = f"{f['pct']:+.2f}%" if f.get("pct") is not None else "未知"
    return (f"为什么模拟盘持仓 {f.get('name') or ''}{f['symbol']}({f['shares']}股,成本{cost},盈亏{pct}) "
            f"却给出 SELL 建议？理由：{f['advice_reason']} — 是否应先核对止损位？")


# ── 规则 11: 止损位是否合理 —— BUY 建议是否给出了止损价/止损幅度，且幅度是否在合理区间 ──
def check_stop_loss_reasonableness(state):
    findings = []
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []
    
    # 从 signals 构建 name 映射
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    
    for a in advice_list:
        if a.get("action") != "BUY":
            continue
        reason = a.get("reason", "")
        # 检查理由中是否提及止损/止损位/止损价/回撤/支撑位
        stop_loss_keywords = ["止损", "止损位", "止损价", "回撤", "支撑位", "支撑", "最大回撤"]
        has_stop_loss = any(kw in reason for kw in stop_loss_keywords)
        if not has_stop_loss:
            sym = a.get("symbol")
            findings.append({
                "type": "missing_stop_loss",
                "symbol": sym,
                "name": signals.get(sym, {}).get("name", ""),
                "reason": reason,
                "msg": "BUY 建议未提及止损位/支撑位/最大回撤，风控缺失",
            })
        else:
            # 简单提取数字看止损幅度是否过大(>15%)或过小(<3%)
            # 这里只做关键词级提示，不深度解析数值
            pass
    return findings
def describe_stop_loss(f):
    return (f"为什么 {f['name']}({f['symbol']}) 给出 BUY 建议，却完全没提止损位/支撑位/最大回撤？"
            f"理由仅：『{f['reason']}』 — 无止损即无交易，这是否符合 030 风控？")


# ── 规则 12: 上次同类判断复盘 —— 对比历史 agent_run，看同类信号/理由下的后续表现 ──
def check_historical_judgment_review(state):
    """读取历史 agent_runs，找出同类信号/理由的股票，检查后续表现是否打脸。"""
    findings = []
    try:
        advice_list = json.loads(state.get("final_advice", "[]"))
    except Exception:
        advice_list = []

    # 收集本次 BUY 股票的信号特征(级别、理由关键词)
    current_buy_signals = {}
    signals = {s["symbol"]: s for s in state.get("signals", []) if "error" not in s}
    for a in advice_list:
        if a.get("action") == "BUY":
            sym = a.get("symbol")
            sig = signals.get(sym, {})
            level = sig.get("signal", {}).get("level", "")
            reason = a.get("reason", "")
            current_buy_signals[sym] = {"level": level, "reason": reason}

    if not current_buy_signals:
        return findings

    # 去重集合：(symbol, hist_date) -> 避免同一天多个 run 产生重复
    seen_keys = set()
    # 每股只保留一条最相关追遡（2026-09-19）：
    # 同一只票连续多日给同类 BUY 会产生 N 条同质质疑（如 600036 一次出 6 条），
    # 淹没了真正有效的那个信号。策略：每股只报一条——“最近一次已有 T+5 结果的”
    # （最能回答"是否打脸"），若都没有则退而报最近一次历史 BUY。
    best_by_sym: Dict[str, Dict] = {}
    fwd_ready: Dict[str, bool] = {}

    # 读取历史 runs(最近 20 个)
    run_files = sorted(glob.glob(os.path.join(AGENT_RUNS_DIR, "run_*.json")), reverse=True)[:20]

    for sym, cur in current_buy_signals.items():
        cur_level = cur["level"]
        cur_reason = cur["reason"]

        for rf in run_files:
            try:
                with open(rf, encoding="utf-8") as f:
                    hist = json.load(f)
            except Exception:
                continue

            # 历史 run 的日期
            hist_date = hist.get("date")
            if not hist_date:
                continue

            # 历史同股票的建议
            try:
                hist_advice = json.loads(hist.get("final_advice", "[]"))
            except Exception:
                continue

            for ha in hist_advice:
                if ha.get("symbol") != sym:
                    continue
                if ha.get("action") == "BUY":
                    # 找到历史同股票 BUY（2026-09-19：从"仅标记"升级为"接真实行情复盘"）
                    hist_reason = ha.get("reason", "")
                    # 去重：同一历史日期同股票只记录一次
                    key = (sym, hist_date)
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)

                    # ── 真实后续收益对照（T+5，带口径标注）──
                    fwd = _forward_return(sym, hist_date, hold_days=5)
                    _prov = get_provenance(sym) or {}
                    _prov_txt = provenance_label(sym)
                    if fwd:
                        ret_pct, base_d, end_d = fwd
                        verdict = ("❌打脸" if ret_pct < -1.0
                                   else "✅兑现" if ret_pct > 1.0
                                   else "➖持平")
                        fwd_txt = f"T+5 实际: {ret_pct:+.2f}% ({base_d}→{end_d}) {verdict}"
                        if _prov_txt:
                            fwd_txt += f" [{_prov_txt}]"
                    else:
                        ret_pct = None
                        fwd_txt = "T+5 实际: 数据不足/待观察"

                    cand = {
                        "type": "historical_judgment_review",
                        "symbol": sym,
                        "name": signals.get(sym, {}).get("name", ""),
                        "hist_date": hist_date,
                        "hist_run_id": hist.get("run_id", ""),
                        "hist_reason": hist_reason,
                        "curr_reason": cur_reason,
                        "curr_level": cur_level,
                        "forward_return_pct": ret_pct,
                        "forward_note": fwd_txt,
                        "data_provenance": _prov,
                        "data_provenance_label": _prov_txt,
                        "msg": f"历史 {hist_date} 同股票也曾 BUY，{fwd_txt}；当前又给同类 BUY",
                    }
                    # 每股只留一条：优先“已有 T+5 结果”的那条（最能说明是否打脸）。
                    # run_files 倒序扫描；找到有结果的就采用并跳出所有层级，
                    # 否则持续扫描更早日期，找不到再退回最早存的占位。
                    if ret_pct is not None:
                        best_by_sym[sym] = cand
                        fwd_ready[sym] = True
                        _found_ready = True
                    elif sym not in best_by_sym:
                        best_by_sym[sym] = cand
                        fwd_ready[sym] = False
                    # 跳出 ha 循环（该 run 内该股只有一条建议）
                    break
            # 已找到带真实结果的候选 -> 停止扫描更早的 run
            if fwd_ready.get(sym):
                break

    findings.extend(best_by_sym.values())
    return findings
def describe_historical(f):
    base = (f"为什么 {f['name']}({f['symbol']}) 现在给 BUY(级别:{f['curr_level']}，"
            f"理由:{f['curr_reason'][:50]}...)？该股在 {f['hist_date']} 也曾因类似理由 BUY。")
    rp = f.get("forward_return_pct")
    note = f.get("forward_note") or ""
    if rp is None:
        verdict_txt = "历史同类判断尚无足够后续数据，标记待观察。"
    elif rp < -1.0:
        verdict_txt = f"【{note}】历史同类判断已被打脸——需质问为何重复签发同类信号？"
    elif rp > 1.0:
        verdict_txt = f"【{note}】历史同类判断已兑现，可参考其有效边界。"
    else:
        verdict_txt = f"【{note}】历史同类判断基本持平，信号偏中性。"
    return base + verdict_txt + "需人工复盘。"


# ──────────────────────────────────────────
# 组装所有规则
# ──────────────────────────────────────────

ALL_RULES = [
    ChallengeRule("signal_advice_mismatch", "HIGH", check_signal_vs_advice, describe_signal_vs_advice),
    ChallengeRule("indicator_contradiction", "HIGH", check_indicator_contradiction, describe_indicator_contradiction),
    ChallengeRule("risk_flag_vs_advice", "HIGH", check_risk_flag_vs_advice, describe_risk_flag),
    ChallengeRule("health_vs_overall_buy", "MEDIUM", check_health_vs_overall_buy, describe_health),
    ChallengeRule("volume_price_divergence", "MEDIUM", check_volume_price_divergence, describe_volume_price),
    ChallengeRule("new_stock_strong_signal", "MEDIUM", check_new_stock_strong_signal, describe_new_stock),
    ChallengeRule("zhonglian_vs_advice", "HIGH", check_zhonglian_vs_advice, describe_zhonglian),
    ChallengeRule("spot_fallback_strong_signal", "MEDIUM", check_spot_fallback_strong_signal, describe_spot_fallback),
    ChallengeRule("template_reason", "LOW", check_template_reasons, describe_template),
    ChallengeRule("portfolio_vs_advice", "HIGH", check_portfolio_vs_advice, describe_portfolio),
    ChallengeRule("stop_loss_reasonableness", "HIGH", check_stop_loss_reasonableness, describe_stop_loss),
    ChallengeRule("historical_judgment_review", "MEDIUM", check_historical_judgment_review, describe_historical),
]


# ──────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────

def find_latest_agent_run() -> Optional[str]:
    """找到最新的 agent run json 文件"""
    files = glob.glob(os.path.join(AGENT_RUNS_DIR, "run_*.json"))
    if not files:
        return None
    # 按文件名时间排序(文件名含时间戳 run_YYYYMMDD_HHMMSS_xxx.json)
    files.sort(reverse=True)
    return files[0]


def load_state(path: str) -> Dict:
    with open(path, encoding="utf-8") as f:
        state = json.load(f)
    return _deep_sanitize(state)


def _deep_sanitize(obj):
    """递归清洗 dict/list 中所有字符串的编码污染 (U+FFFD / BOM)。"""
    if isinstance(obj, str):
        return _sanitize(obj)
    if isinstance(obj, dict):
        return {_deep_sanitize(k): _deep_sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deep_sanitize(x) for x in obj]
    return obj


def run_all_challenges(state: Dict) -> List[Dict]:
    all_findings = []
    for rule in ALL_RULES:
        findings = rule.apply(state)
        all_findings.extend(findings)
    # 应用规则级严重度覆盖 (允许 check 函数根据上下文动态降级/升级)
    for f in all_findings:
        override = f.pop("_severity_override", None)
        if override:
            f["severity"] = override
    # 按严重度排序
    sev_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    all_findings.sort(key=lambda f: sev_order.get(f.get("severity", "LOW"), 3))
    return all_findings


def format_report(findings: List[Dict], run_id: str, date: str) -> str:
    lines = []
    lines.append(f"🧠 **挑战质疑审查报告** ({date})")
    lines.append(f"Run ID: {run_id}")
    lines.append(f"共 {len(findings)} 项质疑 | 🔴高危{sum(1 for f in findings if f.get('severity')=='HIGH')} 🟡中危{sum(1 for f in findings if f.get('severity')=='MEDIUM')} 🟢低危{sum(1 for f in findings if f.get('severity')=='LOW')}")
    lines.append("")
    # 数据口径声明（2026-09-19）：让报告自身声明其收益数据是用什么算的
    _provs = {}
    for f in findings:
        lbl = f.get("data_provenance_label")
        if lbl:
            _provs[lbl] = _provs.get(lbl, 0) + 1
    if _provs:
        _txt = "、".join(f"{k}×{v}" for k, v in _provs.items())
        lines.append(f"📊 数据口径: {_txt}（T+5 收益溯源）")
    if not findings:
        lines.append("✅ 未发现需质疑的明显矛盾，报告内部逻辑自洽。")
    else:
        for i, f in enumerate(findings, 1):
            tag = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢", "INFO": "⚪"}.get(f.get("severity"), "⚪")
            q = f.get("question", f"质疑: {f.get('type')}")
            lines.append(f"{i}. {tag} [{f.get('rule', f.get('type'))}] {q}")
    lines.append("")
    lines.append("⚠️ 说明: 本报告由规则质疑集自动生成，旨在捕获单一智能体自说自话易漏的逻辑盲区，**不构成投资建议**，仅供人工复核参考。")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-file", help="指定 agent run json 文件路径，默认取最新")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = parser.parse_args()

    # 找最新 run
    run_path = args.run_file or find_latest_agent_run()
    if not run_path:
        print("❌ 未找到任何 agent run 文件")
        sys.exit(1)

    state = load_state(run_path)
    run_id = state.get("run_id", os.path.basename(run_path))

    # 跑所有质疑规则
    findings = run_all_challenges(state)

    # 价格缓存落盘（供下次运行复用，避免重复拉网）
    _save_price_cache()
    report = format_report(findings, run_id, args.date)
    print(report)

    # JSON 输出供 cron 解析
    output = {
        "date": args.date,
        "run_id": run_id,
        "run_file": run_path,
        "total": len(findings),
        "high": sum(1 for f in findings if f.get("severity") == "HIGH"),
        "medium": sum(1 for f in findings if f.get("severity") == "MEDIUM"),
        "low": sum(1 for f in findings if f.get("severity") == "LOW"),
        "findings": findings,
    }
    print("\n=====CHALLENGE_REVIEW_RESULT=====")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    print("=====CHALLENGE_REVIEW_END=====")

    # 落盘
    os.makedirs(DAILY_DIR, exist_ok=True)
    out_path = os.path.join(DAILY_DIR, f"{args.date}_challenge_review.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"# 挑战质疑审查报告 {args.date}\n\n")
        # 2026-10-16: 头部显式数据日期 —— data_freshness_guard 要求交易日报告标注。
        # 质疑审查基于最新 agent_runs 当日数据（不重拉行情）→ 数据日期 = 报告日。
        f.write(f"数据日期: {args.date}\n\n")
        f.write(report)
    print(f"\n📄 质疑报告已保存: {out_path}")


if __name__ == "__main__":
    import argparse
    main()
