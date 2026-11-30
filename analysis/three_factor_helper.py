#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
三因素共振门控 —— 共享判定模块
================================
供 adaptive_dual(模拟盘/仲裁) 与 nodes(规则建议) 共用。

纯加权评分制（用户拍板 2026-08-21 更新）：
  buy_score = 技术×0.45 + 基本面×0.30 + 情绪×0.25
  BUY 条件：buy_score >= 60
  - 无任何一票否决：即使极端恐慌（情绪低），只要技术+基本面足够强，
    加权分仍可到 60 以上，允许买入（技术+基本面足以推动强买）。
  - 情绪分/基本面分每日缓存（情绪全市场共享，基本面按个股）
  - 技术分由各调用方自带（信号级/仲裁已含），本模块负责加权合成

用法：
  from analysis.three_factor_helper import ResonanceGate
  gate = ResonanceGate()                       # 首次调用构建缓存
  ok, info = gate.check_buy(symbol)            # 返回 (是否通过, 明细dict)
  gate.sentiment                                 # 当日情绪分 0~100
"""
import os, sys, time, json
from datetime import datetime

# 网络兜底：进程级 socket 默认超时（防数据源挂起导致永久阻塞）
try:
    from analysis.net_guard import install_default_timeout as _install_net_timeout
    _install_net_timeout()
except ImportError:
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    from analysis.net_guard import install_default_timeout as _install_net_timeout
    _install_net_timeout()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FUND_BUY = 40      # 基本面参考分（不再一票否决，仅用于 reason 参考）
SENT_BUY = 60      # 情绪参考分（不再一票否决，仅用于 reason 参考）
# 加权评分买入线（2026-10-18 标定下调 60→55，见 check_buy docstring 第 2 条）
GATE_BUY_LINE = float(os.getenv("GATE_BUY_LINE", "55"))
BUY_LINE = GATE_BUY_LINE  # 兼容旧引用
W_TECH, W_FUND, W_SENT = 0.45, 0.30, 0.25   # 三因素权重


class ResonanceGate:
    """三因素共振门控：情绪(全市场) + 基本面(按个股)，技术维度由调用方提供。"""

    def __init__(self, cache_ttl: int = 6 * 3600):
        self._sentiment = None
        self._sent_ts = 0.0
        self._fund_cache = {}
        self._cache_ts = 0.0
        self.ttl = cache_ttl
        self._build_fund = None  # 惰性注入，避免循环 import

    # ---- 情绪维度（全市场共享，缓存6h）----
    def sentiment(self) -> dict:
        now = time.time()
        if self._sentiment is not None and (now - self._sent_ts) < self.ttl:
            return self._sentiment
        # 2026-11-27 三级链（用户拍板「最该动」#1）：乐咕接口偶发 "No tables found"
        # （页面无表格时 pandas read_html 报错，今晨 06:57 实证压住 3 个技术90 强买入），
        # 兕底 = legu_activity_capture 每日已落盘的历史文件（同源同解析，零额外网络）。
        # 都失败 → score=None 传播（缺失 ≠ 中性），策略由判定层 fail_closed。
        sent = None
        last_err = None
        for attempt in range(2):  # 实时源重试 1 次（间隔 1s）
            try:
                import akshare as ak
                df = ak.stock_market_activity_legu()
                kv = {str(r["item"]): r["value"] for _, r in df.iterrows()}
                up = self._ff(kv.get("上涨")); down = self._ff(kv.get("下跌"))
                active = self._ff(kv.get("活跃度"))
                total = (up or 0) + (down or 0)
                if up is None or down is None or total <= 0:
                    raise RuntimeError(f"字段缺失 keys={sorted(kv)[:6]}")
                up_ratio = up / total
                active_norm = (active / 100.0) if active is not None else 0.5
                score = round(up_ratio * 70 + active_norm * 30, 1)
                sent = {
                    "score": score, "up_ratio": round(up_ratio, 3),
                    "up": up, "down": down, "active_pct": active,
                    "date": kv.get("统计日期", ""), "source": "legu_live"}
                break
            except Exception as e:
                last_err = e
                time.sleep(1.0)
        if sent is None:
            sent = self._sentiment_from_history(last_err)
        self._sentiment = sent
        self._sent_ts = now
        return sent

    @staticmethod
    def _sentiment_from_history(last_err=None) -> dict:
        """兜底：乐咕历史快照（legu_activity_capture 交易日 15:10 落盘）。
        三级兜底（2026-11-30 修复「06:00 盘前 run 情绪恒缺失」事故链）：
          tier1 优先**今日**条目（收盘后口径，与实时源一致）；
          tier2 今日缺失时退到**最新历史条目**（通常是 T-1），标注 stale=T-1 ——
                 06:00 盘前 run_agent 调用时，实时源失败（页面未更新无表格）且今日尚未落盘，
                 旧逻辑在此直接 score=None → fail_closed 压住 3 只技术90强买（11-27/11-30 实证）；
                 用 T-1 情绪虽陈旧，但盘前决策本就基于昨日收盘信息，时序合法（不构成前视）。
          tier3 历史文件完全为空 → score=None 传播（不静默填旧数据）。"""
        from datetime import datetime as _dt
        hist_path = os.path.join(WORKSPACE, "data", "market_activity_legu_history.json")
        today = _dt.now().strftime("%Y-%m-%d")
        try:
            with open(hist_path, encoding="utf-8") as f:
                hist = json.load(f)
            # tier1: 今日条目
            rec = hist.get(today) or {}
            stale = False
            if not rec.get("up") or not rec.get("down"):
                # tier2: 最新历史条目（T-1）
                if hist:
                    latest_key = max(hist.keys())
                    rec = hist.get(latest_key) or {}
                    stale = (latest_key != today)
            up, down = rec.get("up"), rec.get("down")
            if up is None or down is None or (up + down) <= 0:
                raise RuntimeError("历史文件无完整条目")
            up_ratio = rec.get("up_ratio") or (up / (up + down))
            active_pct = rec.get("active_pct")
            active_norm = (active_pct / 100.0) if active_pct is not None else 0.5
            score = round(up_ratio * 70 + active_norm * 30, 1)
            detail = f"历史文件兜底(source=legu_history, stat_date={rec.get('stat_date', today)}"
            if stale:
                detail += ",stale=T-1"
            detail += ")"
            if last_err:
                detail += f" 实时失败:{str(last_err)[:30]}"
            return {"score": score, "up_ratio": round(up_ratio, 3),
                    "up": up, "down": down, "active_pct": active_pct,
                    "date": rec.get("stat_date", today), "source": "legu_history",
                    "detail": detail}
        except Exception as _he:
            return {"score": None, "up_ratio": 0,
                    "detail": f"情绪获取失败:{str(last_err or _he)[:40]}"}

    # ---- 基本面维度（按个股，会话加固已内置）----
    def fundamental(self, symbol: str) -> dict:
        cached = self._fund_cache.get(symbol)
        if cached is not None:
            return cached
        res = self._fetch_fund_resonance(symbol)
        self._fund_cache[symbol] = res
        return res

    def _fetch_fund_resonance(self, symbol: str) -> dict:
        """获取该股基本面板分（截面归一）。首次调用全池构建归一基准。"""
        # 惰性加载 three_factor_resonance 的取数函数（避免重复实现）
        try:
            from analysis.three_factor_resonance import fetch_fund
        except Exception:
            from analysis import three_factor_resonance as _tfr
            fetch_fund = _tfr.fetch_fund
        got = None
        for _ in range(2):
            r = fetch_fund(symbol, "")
            if r.get("roe") is not None or r.get("np_margin") is not None or r.get("yoy_pni") is not None:
                got = r; break
            time.sleep(0.5)
        if got is None:
            got = fetch_fund(symbol, "")
        # 构建全池归一基准（保证截面一致）
        try:
            from analysis.service import WATCHLIST
        except Exception:
            WATCHLIST = []
        roes = []; yoys = []; npms = []
        # 只取当前股：简化版单点归一（若全池不可得，用硬阈值）
        roe, yoy, npm = got.get("roe"), got.get("yoy_pni"), got.get("np_margin")
        s_roe = self._norm01(abs(roe or 0), None, 0, 0.25)          # 0~25% ROE
        s_yoy = self._norm01(yoy, None, -100, 100)                  # -100%~100%增速
        s_npm = self._norm01(npm, None, 0, 30)                      # 0~30% 净利率
        parts = [p for p in (s_roe, s_yoy, s_npm) if p is not None]
        score = round(sum(parts) / len(parts) * 100, 1) if parts else None
        return {
            "score": score, "roe": roe, "yoy_pni": yoy, "np_margin": npm,
            "stat": got.get("stat"),
        }

    @staticmethod
    def _norm01(v, _col, lo, hi):
        if v is None:
            return None
        if hi <= lo:
            return 0.5
        return max(0.0, min(1.0, (v - lo) / (hi - lo)))

    @staticmethod
    def _ff(v):
        try:
            if v is None or v == "" or v == "--":
                return None
            return float(str(v).replace("%", "").replace(",", ""))
        except Exception:
            return None

    # ---- 门控判定（情绪+基本面两维；技术由调用方传入）----
    def check_buy(self, symbol: str, tech_score: float = None) -> tuple:
        """返回 (是否通过BUY门控, 明细dict)。

        2026-10-18 口径修订（用户拍板方案 A，ERR-20261018-C03）：
          1. **缺失 ≠ 中性**：情绪/基本面取数失败时以 None 传播，绝不再按 50 计入。
             原实现让「技术90 + 双缺」= 68 分恒过线，缺失惩罚方向反了。
          2. **门槛下调 60 → GATE_BUY_LINE(55)**：标定研究
             (analysis/research/*_gate_threshold_study.json, 1062 采样/615 日) 显示
             代理分 65~70 档超额不优于 50~55 档（差 +0.12pp，CI95 [-2.36,+2.16] 含 0），
             原 60 线无区分度 → 取下界（比全样本均值 +0.44% 高出 3.4pp 的历史拦截下限 52）。
             调高门槛会让全池几乎全拦（实测 65 线拦截 1019/1062 = 96%），不可采纳。
          3. **缺失项处置由 GATE_MISSING_POLICY 决定**（默认 fail_closed）：
               fail_closed —— 任一维缺失即不放行（缺数据=不买，防假共振）
               fail_open   —— 缺失维按 50 计（旧行为，仅紧急回退用）
               ignore      —— 缺失维从加权中剔除，剩余权重重归一
          3b. 技术分缺失（tech_score=None）仍按 90 计：调用方走到这里即代表
              信号层已确认强买，此口径与生产历史一致，不改。

        2026-10-18 门控 alpha 来源定性（analysis/research/2026-10-18_gate_alpha_decomposition.md）：
          全市场情绪口径下标定 55 线拦截差异 -2.17%（显著），深挖分解后确认：
            * 门控 alpha 的主因子 = **基本面（fund）**，情绪（sent）是**放大器**不是独立信号；
            * 消融：完整三维 -2.17% > 仅基本面 -1.44% > 仅情绪 -0.63%；
            * 弱市日强票照样 +0.43%，弱市日弱票才 -1.12% → alpha 来自「躲弱票」而非「躲弱市」；
            * 「弱基本面 × 弱市」的交互才是门控抓到的危险组合。
          定位：本门控是**弱票过滤器**（基本面主驱动 + 情绪放大），不是情绪择时器。
          生产情绪维是实时乐咕口径（up_ratio×70 + active×30），与回测全市场重建对齐
          （2026-10-16 up_ratio 偏差 0.38pp），无需改代码。
          4. **时序前提（2026-10-18 验证坐实，见 gate_alpha_decomposition 报告）**：
             本门控情绪维用「当日」全市场涨跌家数，合法性依赖**盘后决策时序**——
             生产三处调用（portfolio-sim 15:40 / agent 18:30）均在 T 日收盘后，
             当日涨跌家数（乐咕 15:00 统计）决策时点可知，不构成前视。
             验证：用 T-1 日情绪时 55 线完全不显著（-0.45%，CI 含 0）→ 本门控 alpha
             依赖当日情绪即时性。**若未来任何盘中链路接入 check_buy，当日情绪必须
             换成盘中实时快照并重新标定，禁止沿用收盘口径。**
        """
        sent = self.sentiment()
        fund = self.fundamental(symbol)
        sent_score = sent.get("score")            # 可能 None（缺失）
        fund_score = fund.get("score")            # 可能 None（缺失）
        tech = tech_score if tech_score is not None else 90.0

        missing = []
        if sent_score is None:
            missing.append(f"情绪({sent.get('detail', '缺失')})")
        if fund_score is None:
            missing.append("基本面")

        policy = (os.getenv("GATE_MISSING_POLICY", "fail_closed") or "fail_closed").lower()
        reasons = []
        buy_score = None
        if missing and policy == "fail_closed":
            ok = False
            reasons.append(f"数据缺失不买入[{'/'.join(missing)}]（fail_closed）")
        else:
            weights = {"tech": W_TECH, "fund": W_FUND, "sent": W_SENT}
            parts = {"tech": tech}
            if fund_score is not None:
                parts["fund"] = fund_score
            if sent_score is not None:
                parts["sent"] = sent_score
            if missing and policy == "fail_open":       # 旧行为回退
                if fund_score is None:
                    parts["fund"] = 50.0
                if sent_score is None:
                    parts["sent"] = 50.0
            wsum = sum(weights[k] for k in parts)
            if wsum <= 0:
                ok = False
                reasons.append("无可用因子")
            else:
                buy_score = round(sum(v * weights[k] for k, v in parts.items()) / wsum, 1)
                ok = buy_score >= GATE_BUY_LINE
                if missing:
                    reasons.append(f"缺失维剔除({'/'.join(missing)})后重归一")

        # 诊断信息
        if tech < 60:
            reasons.append(f"技术{tech:.0f}偏弱")
        if fund_score is not None and fund_score < FUND_BUY:
            reasons.append(f"基本面{fund_score:.0f}偏低(ROE{fund.get('roe')}/增速{fund.get('yoy_pni')})")
        if sent_score is not None and sent_score < 30:
            reasons.append(f"情绪极低{sent_score:.0f}(极端恐慌)")
        elif sent_score is not None and sent_score < SENT_BUY:
            reasons.append(f"情绪{sent_score:.0f}偏弱(全市场涨跌占比{sent.get('up_ratio',0):.0%})")
        reason = "三因素加权共振通过，可买入" if ok else (";".join(reasons) if reasons else "加权分未达买入线")
        info = {
            "tech": tech, "fundamental": fund_score, "sentiment": sent_score,
            "buy_score": buy_score, "ok": ok, "missing": missing, "policy": policy,
            "line": GATE_BUY_LINE,
            "reason": (f"buy_score={buy_score}(线{GATE_BUY_LINE}; 技术{tech:.0f},"
                        f"基本面{fund_score if fund_score is not None else '缺失'},"
                        f"情绪{sent_score if sent_score is not None else '缺失'})：{reason}"),
        }
        return ok, info


if __name__ == "__main__":
    g = ResonanceGate()
    s = g.sentiment()
    print(f"📊 情绪分: {s}")
    for sym in ["600036", "601865", "300285", "000157"]:
        ok, info = g.check_buy(sym, tech_score=88)
        print(f"{sym}: {'✅通过' if ok else '❌拦截'} | {info['reason']}")
