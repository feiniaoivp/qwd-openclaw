#!/usr/bin/env python3
"""
动态仓位计算器 (030体系核心仓位管理模块)
=========================================
替代 portfolio_sim.py 中固定 10万/股 的分配逻辑
输入：市场阶段 + 情绪周期 + 健康度分 + 致命风险状态 + 总资金
输出：动态仓位计划，含总仓位上限、单股上限、方向分配、买入信号乘数

完全对齐 030 仓位矩阵：
| 仓位矩阵 | 冰点 | 修复 | 高潮 |
|---------|------|------|------|
| **上升趋势** | 5成 | 7-8成 | 5成 |
| **震荡筑底** | 3成 | 5成 | 3成 |
| **下跌趋势** | 1-2成 | 2-3成 | 空仓或1成 |
| **致命风险触发** | 0 | 0 | 0 |
"""

import os
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import shutil

def _bak(path):
    """写前 .bak 备份（backup_guard 铁律 2026-10-31 接入；失败仅告警不阻断）"""
    try:
        if os.path.exists(path):
            shutil.copy2(str(path), str(path) + ".bak")
    except Exception as _e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {_e}", file=sys.stderr)


WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
DATA_DIR = os.path.join(WORKSPACE, "data")
ADAPTIVE_PARAMS_FILE = os.path.join(WORKSPACE, "data", "adaptive_params.json")
os.makedirs(DATA_DIR, exist_ok=True)

# 单一事实来源：参考总本金（从 portfolio_core 引入，避免硬编码重复）
try:
    from analysis.portfolio_core import REFERENCE_TOTAL_CAPITAL
except ImportError:
    REFERENCE_TOTAL_CAPITAL = 2_700_000  # 兜底（与 portfolio_core 单一事实来源一致）

# ═══════════════════════════════════════════════════════════════
# 030 仓位矩阵（硬编码核心参数，仅允许微调范围内调整）
# ═══════════════════════════════════════════════════════════════

POSITION_MATRIX = {
    "上升趋势": {"冰点": 0.50, "修复": 0.75, "高潮": 0.50},
    "震荡筑底": {"冰点": 0.30, "修复": 0.50, "高潮": 0.30},
    "下跌趋势": {"冰点": 0.15, "修复": 0.25, "高潮": 0.05},
    "致命风险": {"冰点": 0.00, "修复": 0.00, "高潮": 0.00},
}

# 健康度分 → 仓位乘数（健康度作为矩阵基础上的调节器）
HEALTH_MULTIPLIER = {
    (8, 10): 1.0,   # 健康，全额执行矩阵仓位
    (6, 7): 0.8,    # 正常，打八折
    (4, 5): 0.5,    # 偏弱，减半
    (1, 3): 0.2,    # 恶劣，仅两成
}

# 单股最大仓位限制（占总资金比例）
SINGLE_STOCK_MAX = {
    "上升趋势": {"冰点": 0.08, "修复": 0.12, "高潮": 0.08},
    "震荡筑底": {"冰点": 0.05, "修复": 0.08, "高潮": 0.05},
    "下跌趋势": {"冰点": 0.03, "修复": 0.05, "高潮": 0.02},
    "致命风险": {"冰点": 0.00, "修复": 0.00, "高潮": 0.00},
}

# 加载自适应参数（含ATR止损/仓位参数）
def load_adaptive_params():
    if os.path.exists(ADAPTIVE_PARAMS_FILE):
        try:
            with open(ADAPTIVE_PARAMS_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {"stocks": {}}

# 单日单方向最大仓位（占总仓位上限比例）
DIRECTION_MAX_RATIO = 0.60  # 单日单方向不超过总仓位上限的60%

# ════════════════════════════════════════════════════════════════
# 030 微调规则配置区（护栏内可调，周复盘时按需微调）
# ═══════════════════════════════════════════════════════════════
# 所有微调必须在下述范围内，超出即为破坏护栏，禁止修改

# 仓位矩阵微调范围（当前值 ± 调整步长，不得超出边界）
POSITION_MATRIX_ADJUSTABLE = {
    "上升趋势": {"修复": {"current": 0.7, "min": 0.65, "max": 0.80, "step": 0.05}},
    "震荡筑底": {"修复": {"current": 0.50, "min": 0.40, "max": 0.60, "step": 0.05}},
    "下跌趋势": {"冰点": {"current": 0.15, "min": 0.10, "max": 0.20, "step": 0.05}},
}

# 健康度乘数微调范围
HEALTH_MULTIPLIER_ADJUSTABLE = {
    (8, 10): {"current": 0.95, "min": 0.9, "max": 1.0, "step": 0.05},
    (6, 7): {"current": 0.8, "min": 0.7, "max": 0.9, "step": 0.05},
    (4, 5): {"current": 0.5, "min": 0.4, "max": 0.6, "step": 0.05},
    (1, 3): {"current": 0.2, "min": 0.1, "max": 0.3, "step": 0.05},
}

# 单日单方向上限微调范围
DIRECTION_MAX_RATIO_ADJUSTABLE = {"current": 0.60, "min": 0.50, "max": 0.70, "step": 0.05}

# 核心仓单票上限微调范围（仅上升/震荡修复阶段）
CORE_SINGLE_MAX_ADJUSTABLE = {
    "上升趋势": {"修复": {"current": 0.15, "min": 0.12, "max": 0.18, "step": 0.02}},
    "震荡筑底": {"修复": {"current": 0.08, "min": 0.06, "max": 0.10, "step": 0.02}},
}

# 卫星仓单票上限微调范围
SAT_SINGLE_MAX_ADJUSTABLE = {
    "上升趋势": {"修复": {"current": 0.08, "min": 0.06, "max": 0.10, "step": 0.02}},
    "震荡筑底": {"修复": {"current": 0.05, "min": 0.03, "max": 0.08, "step": 0.02}},
}

# 验证评分阈值微调范围
VALIDATION_SCORE_THRESHOLD_ADJUSTABLE = {"current": 25, "min": 22, "max": 28, "step": 1}
VALIDATION_SHARPE_THRESHOLD_ADJUSTABLE = {"current": 0.25, "min": 0.20, "max": 0.30, "step": 0.05}

# 硬护栏（绝不可配置，仅作文档记录）
HARD_GUARDRAILS = {
    "fatal_risk_core_recognition_seal": 60_0000_0000,      # 核心辨识度跌停封单 ≥ 60亿
    "fatal_risk_core_large_seal": 100_0000_0000,            # 核心大票跌停封单 ≥ 100亿
    "fatal_risk_core_leader_drop": -3.0,                    # 核心中军竞价 ≤ -3%
    "fatal_position_zero": 0.0,                             # 致命风险触发时仓位 = 0%
    "health_buy_ban": 4,                                    # 健康度 < 4 禁买
    "health_buy_half": 6,                                   # 健康度 < 6 买入乘数 ≤ 0.5
    "direction_max_ratio_ceiling": 0.70,                    # 单日单方向上限天花板 70%
    "core_single_max_ceiling": 0.20,                        # 核心仓单票上限天花板 20%
    "sat_single_max_ceiling": 0.08,                         # 卫星仓单票上限天花板 8%
    "validation_score_floor": 20,                           # 验证评分地板 20
    "validation_sharpe_floor": 0.15,                        # 验证夏普地板 0.15
}

# 微调操作指引（周复盘时参考）
ADJUSTMENT_GUIDE = """
微调操作指引（周六 weekly-backtest-strategy-refresh 时执行）：

1. 统计指标（近 10 交易日）：
   - 实际平均仓位 / 矩阵上限 占比
   - 止损触发率
   - 胜率（盈利笔数 / 总交易笔数）
   - 夏普比率
   - 最大回撤

2. 微调决策规则：
   a) 若实际仓位长期 < 矩阵上限 70% 且胜率 > 55% → 上调对应阶段矩阵值 +step
   b) 若止损触发率 > 40% 或 最大回撤 > 矩阵上限 × 0.5 → 下调对应阶段矩阵值 -step
   c) 若健康度评分系统性偏高/偏低 → 整体上移/下移健康度乘数 ±step
   d) 若单日单方向频繁触顶 → 上调 DIRECTION_MAX_RATIO +step
   e) 若核心标的确定性高且资金利用率低 → 上调 CORE_SINGLE_MAX +step
   f) 若验证通过策略太少/太多 → 调整 VALIDATION_SCORE_THRESHOLD ±step

3. 执行约束：
   - 每次仅调整 1 个参数
   - 步长严格按定义（0.05 或 0.02 或 1）
   - 修改后必须在护栏范围内
   - 记录到 data/param_change_log.json（自动由 weekly cron 完成）
   - 2 周后复盘对比，若指标恶化 → 自动回滚

4. 记录格式：
   {
     "date": "2026-08-17",
     "param": "POSITION_MATRIX.上升趋势.修复",
     "old": 0.75, "new": 0.80,
     "reason": "近10日实际仓位仅62%，胜率58%，资金利用率低",
     "operator": "auto_weekly_review"
   }
"""

# 方向级显式额度（金额硬顶, 覆盖公式推导值）
# 用途: 对指定方向设定独立资金上限, 该方向分配额 = min(公式值, 此上限)
# 维护: 2026-09-14 用户指定 电力设备出海 = ¥200,000
DIRECTION_EXPLICIT_CAP = {
    "电力设备出海": 200_000,
}

# 方向分类映射（监控池股票 -> 方向）
STOCK_DIRECTION_MAP = {
    # 半导体/硬科技
    "600584": "半导体封测", "002156": "半导体封测", "688981": "半导体晶圆",
    "002413": "军工电子", "300124": "工业自动化", "601100": "高端液压",
    # 新能源/锂电
    "300014": "锂电池", "002466": "锂资源", "601865": "光伏玻璃",
    # 高端材料/制造
    "300285": "特种陶瓷", "603308": "特材管材", "002318": "特钢管",
    "600160": "氟化工", "600346": "炼化一体化", "000708": "特钢",
    "300748": "稀土永磁", "002335": "数据中心", "300719": "连接器",
    # 金融/权重
    "600030": "券商", "601066": "券商", "600036": "银行", "601995": "券商",
    "000987": "基建金融", "600570": "金融IT", "605566": "消费电子",
    # 消费/其他
    "600660": "汽车玻璃", "000157": "工程机械", "601061": "有色贸易",
    # 新增：打印机/国产替代
    "002180": "打印机国产替代", "300847": "军工光电",
    # 电力设备/特高压出海 (独立方向)
    "600089": "电力设备出海", "600406": "电力设备出海", "000400": "电力设备出海", "601179": "电力设备出海",
    "600312": "电力设备出海", "002028": "电力设备出海", "002270": "电力设备出海", "002130": "电力设备出海",
}


# ═══════════════════════════════════════════
# 模拟盘激进模式（2026-11-03 用户批准；配置: data/sim_aggressive_config.json）
# 回滚: 配置 enabled=false / 删除文件 / 环境变量 SIM_AGGRESSIVE=0
# 致命风险行(仓位=0)硬保险不放宽
# ═══════════════════════════════════════════
try:
    from analysis.sim_aggressive import AGGR as _AGGR
except Exception as _e:
    print(f"⚠️ sim_aggressive 加载失败, 激进模式禁用: {_e}")
    _AGGR = {"enabled": False}

if _AGGR.get("enabled"):
    _tot_m = float(_AGGR.get("total_limit_multiplier", 1.0))
    _sgl_m = float(_AGGR.get("single_stock_max_multiplier", 1.0))
    _sgl_cap = float(_AGGR.get("single_stock_cap", 0.20))
    for _stage, _row in POSITION_MATRIX.items():
        if _stage == "致命风险":
            continue  # 致命风险仓位=0 硬保险保留
        for _k, _v in _row.items():
            if _v > 0:
                _row[_k] = min(1.0, round(_v * _tot_m, 4))
    for _stage, _row in SINGLE_STOCK_MAX.items():
        if _stage == "致命风险":
            continue
        for _k, _v in _row.items():
            if _v > 0:
                _row[_k] = min(_sgl_cap, round(_v * _sgl_m, 4))
    DIRECTION_MAX_RATIO = float(_AGGR.get("direction_max_ratio", DIRECTION_MAX_RATIO))
    _hfloor = float(_AGGR.get("health_multiplier_floor", 0.2))
    HEALTH_MULTIPLIER = {k: max(v, _hfloor) for k, v in HEALTH_MULTIPLIER.items()}
    print(f"🔥 激进模式已启用(position_sizer): 总仓乘数{_tot_m}x 单股乘数{_sgl_m}x "
          f"(天花板{_sgl_cap:.0%}) 健康度乘数地板{_hfloor} 方向占比{DIRECTION_MAX_RATIO:.0%}")


@dataclass
class PositionPlan:
    """仓位计划数据类"""
    date: str
    total_capital: float
    market_stage: str
    emotion_cycle: str
    health_score: int
    fatal_risk: bool
    high_risk: bool

    # 计算结果
    total_limit_pct: float = 0.0        # 总仓位上限 (0-1)
    total_limit_amount: float = 0.0     # 总仓位上限金额
    single_stock_max_pct: float = 0.0   # 单股最大仓位比例
    single_stock_max_amount: float = 0.0
    direction_allocation: Dict[str, float] = None  # 方向级分配金额
    buy_signal_multiplier: float = 1.0  # 买入信号强度乘数
    risk_warnings: List[str] = None

    def __post_init__(self):
        if self.direction_allocation is None:
            self.direction_allocation = {}
        if self.risk_warnings is None:
            self.risk_warnings = []


class PositionSizer:
    """030 动态仓位计算器（集成ATR波动率仓位）"""

    def __init__(self, total_capital: float = REFERENCE_TOTAL_CAPITAL):
        """
        Args:
            total_capital: 总资金（默认引用 REFERENCE_TOTAL_CAPITAL=270万，统一口径）
        """
        self.total_capital = total_capital
        self.adaptive_params = load_adaptive_params()

    def _get_atr_position(self, symbol: str, entry_price: float, atr_value: float) -> dict:
        """基于ATR计算单股仓位（波动率仓位）
        单笔风险 = 总资金 × risk_per_trade (默认1%)
        止损距离 = atr_mult × ATR
        股数 = 单笔风险金额 / 止损距离
        最大不超过 max_position_pct
        """
        stock_params = self.adaptive_params.get("stocks", {}).get(symbol, {})
        atr_params = stock_params.get("atr_params", {})
        
        stop_mult = atr_params.get("stop_mult", 2.0)
        risk_per_trade = atr_params.get("risk_per_trade", 0.01)
        max_position_pct = atr_params.get("max_position_pct", 0.15)
        
        if atr_value is None or atr_value <= 0 or entry_price <= 0:
            return {"shares": 0, "amount": 0, "stop_loss": 0, "risk_amount": 0}
        
        stop_distance = stop_mult * atr_value
        risk_amount = self.total_capital * risk_per_trade
        shares = int(risk_amount / stop_distance / 100) * 100  # 整百股
        amount = shares * entry_price
        max_amount = self.total_capital * max_position_pct
        
        if amount > max_amount:
            shares = int(max_amount / entry_price / 100) * 100
            amount = shares * entry_price
        
        stop_loss_price = entry_price - stop_distance
        
        return {
            "shares": shares,
            "amount": round(amount, 2),
            "stop_loss": round(stop_loss_price, 2),
            "risk_amount": round(risk_amount, 2),
            "stop_distance": round(stop_distance, 2),
            "entry_price": entry_price,
        }

    def calculate(self,
                  market_stage: str,
                  emotion_cycle: str,
                  health_score: int,
                  fatal_risk: dict = None,
                  held_positions: Dict[str, dict] = None,
                  watchlist: List[str] = None,
                  atr_map: Dict[str, tuple] = None) -> PositionPlan:
        """
        计算仓位计划

        Args:
            market_stage: 市场阶段 - "上升趋势" / "震荡筑底" / "下跌趋势" / "致命风险"
            emotion_cycle: 情绪周期 - "冰点" / "修复" / "高潮"
            health_score: 市场健康度评分 (1-10)
            fatal_risk: fatal_risk_detector 返回的结果 dict
            held_positions: 当前持仓 {symbol: {shares, cost, market_value, direction}}
            watchlist: 监控池代码列表

        Returns:
            PositionPlan 对象
        """
        today = datetime.now().strftime("%Y-%m-%d")

        # 1. 致命风险覆盖判断
        fatal_triggered = fatal_risk.get("fatal_triggered", False) if fatal_risk else False
        high_risk_triggered = fatal_risk.get("high_risk_triggered", False) if fatal_risk else False

        if fatal_triggered:
            effective_stage = "致命风险"
        else:
            effective_stage = market_stage

        # 2. 基础矩阵仓位
        base_pct = POSITION_MATRIX.get(effective_stage, {}).get(emotion_cycle, 0.0)

        # 3. 健康度乘数
        health_mult = self._get_health_multiplier(health_score)

        # 4. 高风险防御额外降仓（激进模式可配置，关闭时默认0.5与原值一致）
        high_risk_mult = float(_AGGR.get("high_risk_position_mult", 0.5)) if high_risk_triggered else 1.0

        # 5. 最终总仓位上限
        total_limit_pct = round(base_pct * health_mult * high_risk_mult, 4)
        total_limit_pct = max(0.0, min(total_limit_pct, 1.0))  # 夹逼 [0, 1]

        total_limit_amount = round(self.total_capital * total_limit_pct, 2)

        # 6. 单股最大仓位（矩阵基础上限，后续受ATR仓位约束）
        single_max_pct = SINGLE_STOCK_MAX.get(effective_stage, {}).get(emotion_cycle, 0.0)
        single_max_pct = round(single_max_pct * health_mult * high_risk_mult, 4)
        single_max_amount = round(self.total_capital * single_max_pct, 2)

        # 6b. ATR波动率仓位预估（用于买入信号乘数微调；
        #     2026-11-03 接真实 ATR：无真实数据的标的直接跳过，不再伪造）
        atr_position_estimates = {}
        if watchlist:
            atr_position_estimates = self._estimate_atr_positions(watchlist, held_positions, atr_map=atr_map)

        # 7. 买入信号乘数（致命风险/高风险/健康度/ATR仓位综合）
        buy_mult = self._calc_buy_multiplier(fatal_triggered, high_risk_triggered, health_score, atr_position_estimates)

        # 8. 方向级分配建议
        direction_alloc = self._calc_direction_allocation(
            total_limit_amount, held_positions, watchlist, effective_stage, emotion_cycle
        )

        # 9. 风险预警文案
        warnings = self._gen_warnings(fatal_triggered, high_risk_triggered, health_score,
                                      market_stage, emotion_cycle, total_limit_pct)

        plan = PositionPlan(
            date=today,
            total_capital=self.total_capital,
            market_stage=market_stage,
            emotion_cycle=emotion_cycle,
            health_score=health_score,
            fatal_risk=fatal_triggered,
            high_risk=high_risk_triggered,
            total_limit_pct=total_limit_pct,
            total_limit_amount=total_limit_amount,
            single_stock_max_pct=single_max_pct,
            single_stock_max_amount=single_max_amount,
            direction_allocation=direction_alloc,
            buy_signal_multiplier=buy_mult,
            risk_warnings=warnings,
        )

        return plan

    def _get_health_multiplier(self, score: int) -> float:
        """健康度分 → 乘数"""
        for (low, high), mult in HEALTH_MULTIPLIER.items():
            if low <= score <= high:
                return mult
        return 0.2  # 默认最保守

    def _calc_buy_multiplier(self, fatal: bool, high_risk: bool, health: int, atr_estimates: dict = None) -> float:
        """买入信号强度乘数（含ATR仓位约束）"""
        if fatal:
            return 0.0  # 完全禁买（硬保险，激进模式不放宽）
        if high_risk:
            # 激进模式(2026-11-03): 高风险买入乘数可配置；关闭时默认0.3与原值一致
            return float(_AGGR.get("high_risk_buy_mult", 0.3))  # 高风险防御：仅允许极小仓试探
        
        base_mult = 1.0
        if health >= 8:
            base_mult = 1.0
        elif health >= 6:
            base_mult = 0.8
        elif health >= 4:
            base_mult = 0.5
        else:
            base_mult = 0.2
        # 激进模式: 健康度乘数地板（关闭时默认0.2=不改变任何分支值）
        base_mult = max(base_mult, float(_AGGR.get("health_multiplier_floor", 0.2)))
        
        # ATR仓位约束：若预估仓位普遍偏小（高波动），降低乘数
        if atr_estimates:
            # 2026-11-03 修复：除数由硬编码 10.0 改为真实 entry_price
            avg_atr_pct = sum(
                e["stop_distance"] / e["entry_price"] for e in atr_estimates.values() if e.get("entry_price")
            ) / len(atr_estimates) if atr_estimates else 0
            # 简化：如果平均止损距离 > 5%，视为高波动，降权
            if avg_atr_pct > 0.05:
                base_mult *= 0.8
        
        return round(base_mult, 2)

    def _estimate_atr_positions(self, watchlist: List[str], held_positions: Dict[str, dict] = None,
                                atr_map: Dict[str, tuple] = None) -> dict:
        """预估监控池各股票的ATR仓位（用于买入信号乘数微调）。

        2026-11-03 修复（用户拍板「接真实 ATR」）：旧实现 entry_price 硬编码 10.0、
        ATR≈价格 3% 经验值 —— 纯常量伪装成变量，导致 avg_atr_pct 恒 ≈6% > 5% 阈值、
        买入乘数永久 ×0.8（激进 health_multiplier_floor 被静默击穿成 0.4）。
        新口径：仅当调用方提供真实 (close, atr14)（atr_map，来自上一扫描日缓存）
        才参与估算；无真实数据的标的直接跳过（缺数据≠中性假设，10-18 教训）。
        """
        estimates = {}
        atr_map = atr_map or {}
        for symbol in watchlist:
            real = atr_map.get(str(symbol))
            if not real:
                continue  # 无真实数据：跳过，不编造默认值
            entry_price = float(real[0])
            atr_est = float(real[1])
            if entry_price <= 0 or atr_est <= 0:
                continue
            est = self._get_atr_position(symbol, entry_price, atr_est)
            if est["amount"] > 0:
                estimates[symbol] = est
        return estimates

    def _calc_direction_allocation(self,
                                   total_limit: float,
                                   held_positions: Dict[str, dict],
                                   watchlist: List[str],
                                   stage: str,
                                   emotion: str) -> Dict[str, float]:
        """方向级资金分配建议"""
        if not watchlist:
            return {}

        # 统计各方向监控股数量
        dir_counts = {}
        for sym in watchlist:
            direction = STOCK_DIRECTION_MAP.get(sym, "其他")
            dir_counts[direction] = dir_counts.get(direction, 0) + 1

        # 已占用资金（按方向汇总）
        used_by_dir = {}
        if held_positions:
            for sym, pos in held_positions.items():
                direction = STOCK_DIRECTION_MAP.get(sym, "其他")
                mv = pos.get("market_value", 0)
                used_by_dir[direction] = used_by_dir.get(direction, 0) + mv

        # 可用资金 = 总上限 - 已占用
        used_total = sum(used_by_dir.values())
        available = max(0, total_limit - used_total)

        # 简化分配：按监控股数量比例分配可用资金，单方向不超过总上限60%
        total_stocks = sum(dir_counts.values())
        alloc = {}
        for direction, count in dir_counts.items():
            share = count / total_stocks if total_stocks > 0 else 0
            dir_limit = min(total_limit * DIRECTION_MAX_RATIO, available * share)
            # 显式方向硬顶: 该方向分配额不超过 DIRECTION_EXPLICIT_CAP 指定金额
            cap = DIRECTION_EXPLICIT_CAP.get(direction)
            if cap is not None:
                dir_limit = min(dir_limit, cap)
            alloc[direction] = round(max(0, dir_limit - used_by_dir.get(direction, 0)), 2)

        return alloc

    def _gen_warnings(self, fatal: bool, high_risk: bool, health: int,
                      stage: str, emotion: str, total_pct: float) -> List[str]:
        """生成风险预警文案"""
        warnings = []
        if fatal:
            warnings.append("☠️ 触发致命风险：无条件清仓，禁止一切买入，至少空仓1个交易日")
        if high_risk:
            warnings.append(f"🟡 高风险防御：核心中军竞价≤-3%，不开新仓，持仓设日内止损基于ATR")
        if health <= 3:
            warnings.append(f"🔴 市场健康度极差({health}/10)：建议空仓或极小仓位({total_pct:.0%})")
        elif health <= 5:
            warnings.append(f"🟠 市场健康度偏弱({health}/10)：仓位上限已减半({total_pct:.0%})")
        if stage == "下跌趋势" and emotion == "高潮":
            warnings.append("⚠️ 下跌趋势中情绪高潮：极易回落，严控仓位")
        if total_pct == 0:
            warnings.append("🛑 总仓位上限为0：当前不可建任何新仓")
        return warnings


def load_market_context() -> dict:
    """加载市场上下文（从各模块输出文件读取）"""
    context = {
        "market_stage": "震荡筑底",      # 默认值
        "emotion_cycle": "修复",
        "health_score": 5,
        "fatal_risk": {"fatal_triggered": False, "high_risk_triggered": False},
    }

    # 1. 读取市场健康度（含阶段/情绪判断）
    today = datetime.now().strftime("%Y-%m-%d")
    health_path = os.path.join(DATA_DIR, f"market_health_{today}.json")
    if os.path.exists(health_path):
        try:
            with open(health_path) as f:
                health_data = json.load(f)
            summary = health_data.get("summary", {})
            context["health_score"] = summary.get("total_score", 5)
            # 从健康度推断阶段/情绪（简化版）
            score = context["health_score"]
            if score >= 7:
                context["market_stage"] = "上升趋势"
                context["emotion_cycle"] = "修复" if score < 9 else "高潮"
            elif score >= 5:
                context["market_stage"] = "震荡筑底"
                context["emotion_cycle"] = "修复"
            else:
                context["market_stage"] = "下跌趋势"
                context["emotion_cycle"] = "冰点" if score < 3 else "修复"
        except Exception:
            pass

    # 2. 读取致命风险
    fatal_path = os.path.join(DATA_DIR, f"fatal_risk_{today}.json")
    if os.path.exists(fatal_path):
        try:
            with open(fatal_path) as f:
                context["fatal_risk"] = json.load(f)
        except Exception:
            pass

    # 3. 读取持仓状态
    portfolio_path = os.path.join(DATA_DIR, "portfolio_sim_state.json")
    if os.path.exists(portfolio_path):
        try:
            with open(portfolio_path) as f:
                portfolio = json.load(f)
            context["held_positions"] = portfolio.get("positions", {})
        except Exception:
            context["held_positions"] = {}
    else:
        context["held_positions"] = {}

    return context


def save_plan(plan: PositionPlan):
    """保存仓位计划"""
    path = os.path.join(DATA_DIR, f"position_plan_{plan.date}.json")
    _bak(path)
    with open(path, "w") as f:
        json.dump(asdict(plan), f, ensure_ascii=False, indent=2, default=str)


def compute_plan_now(held_positions: dict = None, watchlist: list = None,
                     fatal_risk: dict = None, verbose: bool = True) -> dict:
    """现算仓位计划（单一事实来源）。

    背景（2026-10-17）：position_plan_{date}.json 的写盘链路自 09-08 起无自动化调用方，
    各消费端 fallback 口径分叉（adaptive_dual→next_day_sim 渲染 0%、
    signal_arbitrator 静态兜底 50%、portfolio_core 现算 25%）。
    消费端在文件缺失/为空时应统一调本函数现算，与 portfolio_sim/portfolio_core 同源。

    Returns:
        dict：与 position_plan_{date}.json 相同结构（buy_signal_multiplier /
        single_stock_max_pct / single_stock_max_amount / total_limit_pct /
        total_limit_amount / direction_allocation / risk_warnings）
    """
    ctx = load_market_context()
    sizer = PositionSizer(total_capital=REFERENCE_TOTAL_CAPITAL)
    fatal = fatal_risk if isinstance(fatal_risk, dict) else ctx.get("fatal_risk")
    plan_obj = sizer.calculate(
        market_stage=ctx["market_stage"],
        emotion_cycle=ctx["emotion_cycle"],
        health_score=ctx["health_score"],
        fatal_risk=fatal,
        held_positions=held_positions if held_positions else ctx.get("held_positions", {}),
        watchlist=watchlist if watchlist else None,
    )
    if verbose:
        print(f"ℹ️ position_plan 文件缺失，已用 position_sizer 现算: "
              f"stage={ctx['market_stage']} emo={ctx['emotion_cycle']} "
              f"health={ctx['health_score']} → total={plan_obj.total_limit_pct:.1%} "
              f"单股={plan_obj.single_stock_max_pct:.1%} 乘数={plan_obj.buy_signal_multiplier}x")
    return {
        "buy_signal_multiplier": plan_obj.buy_signal_multiplier,
        "single_stock_max_pct": plan_obj.single_stock_max_pct,
        "single_stock_max_amount": plan_obj.single_stock_max_amount,
        "total_limit_pct": plan_obj.total_limit_pct,
        "total_limit_amount": plan_obj.total_limit_amount,
        "direction_allocation": plan_obj.direction_allocation,
        "risk_warnings": plan_obj.risk_warnings,
    }


def print_brief(plan: PositionPlan):
    """标准化简报"""
    lines = []
    lines.append(f"📐 **030动态仓位计划** ({plan.date})")
    lines.append(f"总资金: ¥{plan.total_capital:,.0f} | 市场阶段: {plan.market_stage} | 情绪周期: {plan.emotion_cycle} | 健康度: {plan.health_score}/10")
    lines.append(f"致命风险: {'是' if plan.fatal_risk else '否'} | 高风险: {'是' if plan.high_risk else '否'}")
    lines.append("")
    lines.append(f"📊 **总仓位上限**: {plan.total_limit_pct:.1%} (¥{plan.total_limit_amount:,.0f})")
    lines.append(f"📈 **单股上限**: {plan.single_stock_max_pct:.1%} (¥{plan.single_stock_max_amount:,.0f})")
    lines.append(f"⚡ **买入信号乘数**: {plan.buy_signal_multiplier:.1f}x")
    lines.append("")
    if plan.direction_allocation:
        lines.append("🎯 **方向级可用额度**:")
        for d, amt in sorted(plan.direction_allocation.items(), key=lambda x: -x[1]):
            if amt > 0:
                lines.append(f"  {d}: ¥{amt:,.0f}")
    lines.append("")
    if plan.risk_warnings:
        lines.append("⚠️ **风险预警**:")
        for w in plan.risk_warnings:
            lines.append(f"  {w}")
    print("\n".join(lines))


def main():
    """独立运行入口：自动加载上下文并计算"""
    context = load_market_context()
    watchlist = list(STOCK_DIRECTION_MAP.keys())

    sizer = PositionSizer(total_capital=REFERENCE_TOTAL_CAPITAL)
    plan = sizer.calculate(
        market_stage=context["market_stage"],
        emotion_cycle=context["emotion_cycle"],
        health_score=context["health_score"],
        fatal_risk=context["fatal_risk"],
        held_positions=context.get("held_positions"),
        watchlist=watchlist,
    )

    save_plan(plan)
    print_brief(plan)

    # stdout JSON
    print("\n=====POSITION_PLAN_RESULT=====")
    print(json.dumps(asdict(plan), ensure_ascii=False, indent=2, default=str))
    print("=====POSITION_PLAN_END=====")


if __name__ == "__main__":
    main()