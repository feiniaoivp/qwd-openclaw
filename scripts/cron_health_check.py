#!/usr/bin/env python3
"""
Cron 健康度检查 & 推送成功率监控
===================================
每 4 小时运行一次，检查：
1. 各推送类 cron 任务的最近成功率（7天窗口）
2. 关键数据源健康状态
3. 失败阈值触发告警（通过 sessions_send 推送到主会话/Telegram）
4. 投递层半失败监控（2026-10-17）：status=ok 但 deliveryStatus=not-delivered 的
   「半失败」不计入成功率（本体成功），连续 >=2 次触发独立 warning 告警。
   背景：best-effort 改造后投递失败降级 diagnostic，status 不再反映投递层健康，
   本维度是投递链路（TLS 潮汐窗 / gateway announce 传输层）的唯一观测口。

输出：JSON 到 stdout（供 cron capture），同时若低于阈值主动推送告警。
"""

import os
import sys
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any

# sys.path 样板（TOOLS.md 强制）
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.net_guard import install_default_timeout
import shutil

def _bak(path):
    """写前 .bak 备份（backup_guard 铁律 2026-10-31 接入；失败仅告警不阻断）"""
    try:
        if os.path.exists(path):
            shutil.copy2(str(path), str(path) + ".bak")
    except Exception as _e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {_e}", file=sys.stderr)

install_default_timeout()

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# ══════════════════════════════════════
# 配置
# ══════════════════════════════════════

# 监控的关键 cron 任务（job_id -> 显示名/阈值）
# artifact_check（2026-11-28 用户批准）：业务口径产物核验——当日产物已落盘则该班记业务成功，
# 与真故障（产物缺失）区分，防「进程超时但业务完成」刷假 degraded。
#   probe: 产物路径模板（{date} 替换）；可选 alt: 多路径候选（任一命中即过）
#   push_marker: 推送失败标记文件（存在=推送失败，不豁免）
MONITORED_JOBS = {
    "87c6b7f9-eb06-4ba6-9105-5d94b93ae8ad": {"name": "盘前深度分析", "min_success_rate": 0.8, "max_consecutive_failures": 3,
     "artifact_check": {"probe": "analysis/daily/{date}_premarket_report.md", "push_marker": "analysis/daily/{date}_push_alert.md"}},
    "c7a8a955-ddb1-4a4b-8f5f-589507d5aa52": {"name": "中联重科盯盘(早)", "min_success_rate": 0.8, "max_consecutive_failures": 3},
    "c57f99fb-b3bc-4957-8c4b-c123dcec3ab3": {"name": "盘中预警(30min)", "min_success_rate": 0.7, "max_consecutive_failures": 5},
    "3950d3cc-0230-4241-a8ff-c0fdea3b33f2": {"name": "每日收盘推送", "min_success_rate": 0.9, "max_consecutive_failures": 2,
     "artifact_check": {"probe": "data/pipeline_cache/close_scan_{date}.json",
                        "alt": ["analysis/daily/{date}_close_scan.md", "analysis/daily/{date}_dual.md"]}},
    "b954c808-fde1-46de-b2b4-8f83bb59d07d": {"name": "全组合模拟盘", "min_success_rate": 0.8, "max_consecutive_failures": 3},
    "ff8df2a8-6ee4-422a-b286-d88c16841bc1": {"name": "中联重科盯盘(收盘)", "min_success_rate": 0.8, "max_consecutive_failures": 3},
    # 2026-11-28: 直接引用新 id（旧 8da42083 已于 11-13 删除重建；name_hint 保留
    # 供 job 再次重建后自动重映射。用户要求清理死 id 引用）
    "45643490-943e-4f60-9493-f81d9424e26e": {"name": "中联重科盯盘(午)", "min_success_rate": 0.8, "max_consecutive_failures": 3, "name_hint": "zhonglian-monitor-noon"},
}

# 告警阈值
ALERT_COOLDOWN_HOURS = 6  # 同一任务告警冷却期

# 投递层半失败告警阈值（2026-10-17 新增）
# 单次 ok+not-delivered 属潮汐噪声（如 04:13 那轮），连续 >=2 次才说明投递链路持续被拦
DELIVERY_ALERT_MIN_CONSEC = 2

# 产物存在性检查（2026-10-21 新增）
# 背景：status=ok ≠ 产物存在。agentTurn 型 cron 的第三种「假 ok」变体：
#   模型收到命令型 prompt 后不执行、反而回问用户，run 照记 ok（23s），产物为零。
#   实证：2026-10-21 盘前报告静默缺失（transcript 坐实：模型 read 完
#   premarket_pipeline.py 后回复「需要我做什么？」即结束；同款 nemotron 的
#   zhonglian-morning 另有 4 次短时长可疑未确证）。
#   既有 cron_noop_guard 只能抓「毫秒级空转」，抓不住「LLM 花几十秒说废话」——
#   唯一可靠判据是产物本身。交易日 + 门时之后，产物必须在盘。
PRODUCT_ARTIFACT_CHECKS = [
    # (显示名, 相对 WORKSPACE 路径模板, 生效门时 HH:MM) — 路径带 {today} 日期戳
    ("盘前深度分析报告", "analysis/daily/{today}_premarket_report.md", "06:45"),
    ("收盘双策略日报", "analysis/daily/{today}_dual.md", "19:00"),
    # 2026-11-12 修正：auction_feed/auction_analyze/auction_signal_push 实际写 data/auction/，
    # 原写作 data/runtime/auction/ 导致每日必报「产物缺失」两连假告警。
    ("竞价快照", "data/auction/{today}_9_25.json", "09:30"),
    ("竞价裁决", "data/auction/decision_{today}.json", "09:35"),
    # 2026-12-09 补：18:30 cron 内部崩渧(TypeError)→降级推送→job 状态仍 ok，
    # artifact_check 清单却无 close_scan 项 → 心跳报「无新 error」漏报至 20:48。
    # close_scan json/md 任一在盘即过（18:30 cron + 人工补跑都写这两个路径）。
    ("收盘全池扫描", "analysis/daily/{today}_close_scan.md", "19:30"),
    ("量化日报", "analysis/backtest/{today}.md", "21:30"),
]

# 无日期戳的滚动覆盖型产物：按「当日 mtime >= fresh_after」判新鲜（2026-10-21 补）。
# gate = 何时开始检查；fresh_after = 当日 mtime 下限（略早于 job 预期写入时刻）。
PRODUCT_MTIME_CHECKS = [
    # (显示名, 相对 WORKSPACE 路径, 生效门时 HH:MM, 当日新鲜下限 HH:MM)
    ("盘前展望", "data/runtime/premarket_outlook_output.json", "08:45", "08:00"),
    ("中联盯盘(早)", "data/runtime/zhonglian_state.json", "09:20", "08:50"),
    ("中联盯盘(收盘)", "data/runtime/zhonglian_state.json", "19:00", "18:00"),
]


def missing_products(now: datetime = None, trading_day: bool = None,
                     exists_fn=None, mtime_fn=None) -> List[Dict[str, str]]:
    """纯函数：返回当前时刻「应存在却缺失」的交易日产物列表。

    now/trading_day/exists_fn/mtime_fn 均可注入（selftest 不触网、不读真实盘面）。
    trading_day 缺省时用 analysis.service.is_trading_day（SSOT，异常可见 + fail-open）。
    """
    now = now or datetime.now()
    if trading_day is None:
        try:
            from analysis.service import is_trading_day  # 交易日判定 SSOT（TOOLS.md 口径）
            trading_day = is_trading_day(now.date())
        except Exception as e:
            log.warning(f"交易日判定不可用（{e}），按交易日处理（fail-open，宁误报不漏报）")
            trading_day = True
    if not trading_day:
        return []
    exists_fn = exists_fn or os.path.exists
    mtime_fn = mtime_fn or os.path.getmtime
    missing = []
    today = now.strftime("%Y-%m-%d")
    for name, pattern, gate in PRODUCT_ARTIFACT_CHECKS:
        gate_h, gate_m = int(gate[:2]), int(gate[3:5])
        if (now.hour, now.minute) < (gate_h, gate_m):
            continue
        path = os.path.join(WORKSPACE, pattern.format(today=today))
        if not exists_fn(path):
            missing.append({"product": name, "expected": path, "gate": gate, "type": "exists"})
    for name, pattern, gate, fresh_after in PRODUCT_MTIME_CHECKS:
        gate_h, gate_m = int(gate[:2]), int(gate[3:5])
        if (now.hour, now.minute) < (gate_h, gate_m):
            continue
        path = os.path.join(WORKSPACE, pattern)
        fresh_h, fresh_m = int(fresh_after[:2]), int(fresh_after[3:5])
        fresh_dt = now.replace(hour=fresh_h, minute=fresh_m, second=0, microsecond=0)
        try:
            m = mtime_fn(path)
        except OSError:
            missing.append({"product": name, "expected": path, "gate": gate,
                            "type": "mtime", "reason": "文件不存在"})
            continue
        if m < fresh_dt.timestamp():
            missing.append({"product": name, "expected": path, "gate": gate,
                            "type": "mtime", "reason": f"当日 mtime 早于 {fresh_after}"})
    return missing

# ══════════════════════════════════════
# Cron API 封装
# ══════════════════════════════════════

def _gateway_request(action: str, payload: Dict = None) -> Any:
    """[已降级为兜底] 旧 HTTP API `POST /api/cron/{action}` 实测 404（2026-09-28）。
    曾因 except 只走 log.debug 静默吞掉 404，导致监控链路断 10 天无人知晓。
    现在失败必须 log.warning 可见（TOOLS.md「except Exception 禁止静默」）。"""
    try:
        import urllib.request
        import urllib.parse
        
        # gateway 默认端口 18789
        url = f"http://127.0.0.1:18789/api/cron/{action}"
        data = json.dumps(payload or {}).encode('utf-8')
        req = urllib.request.Request(
            url,
            data=data,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception as e:
        log.warning(f"[旧HTTP API 已404] gateway cron {action} 不可用(预期内): {type(e).__name__}")
        return None

def _cli_cron(args: List[str], retries: int = 1) -> Any:
    """通过 openclaw CLI 调 gateway cron API（权威路径：本地 CLI 自动带 token 走 WebSocket）。
    CLI 在 gateway 事件循环拥堵时可能间歇性失败/返回空/结构异常——重试 1 次，仍失败才降级。
    每次失败必须 log.warning 可见（TOOLS.md「except Exception 禁止静默」）。

    2026-12-04 预算收紧（600s 整轮不超时）：本地 CLI 调用正常 <2s，90s 超时已过度宽容；
    旧预算最坏 = 每调用 3 尝试×90s ≈ 270s × 多次调用 >> 600s 外层超时（12-04 实证拖死整轮）。
    新预算：45s/次 × 2 尝试 = 90s/调用，配合 main() 全轮 deadline 有界。"""
    import subprocess
    last_err = ""
    for attempt in range(1, retries + 2):
        try:
            proc = subprocess.run(
                ["openclaw", "cron"] + args,
                capture_output=True, text=True, timeout=45,
            )
            if proc.returncode != 0:
                last_err = f"退出码 {proc.returncode}: {proc.stderr[:200]}"
            else:
                data = json.loads(proc.stdout)
                if isinstance(data, dict) and ("jobs" in data or "entries" in data):
                    return data
                last_err = f"返回结构异常: {str(data)[:120]}"
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
        log.warning(f"openclaw cron {' '.join(args[:2])} 第{attempt}次失败: {last_err}")
    return None

def cron_list() -> List[Dict]:
    """获取所有 cron 任务列表：CLI 优先（权威），HTTP 兜底"""
    result = _cli_cron(["list", "--json"])
    if result and result.get("jobs"):
        return result["jobs"]
    result = _gateway_request("list", {"includeDisabled": True})
    return result.get("jobs", []) if result else []

def get_cron_runs(job_id: str, limit: int = 100) -> List[Dict]:
    """获取指定任务的最近运行记录：CLI 优先（权威），HTTP 兜底"""
    result = _cli_cron(["runs", "--id", job_id, "--limit", str(limit)])
    if result is not None and "entries" in result:
        return result.get("entries", [])
    result = _gateway_request("runs", {"jobId": job_id, "limit": limit})
    return result.get("entries", []) if result else []


# ══════════════════════════════════════
# 备用方案：直接读取 cron 运行历史（如果有本地落盘）
# ══════════════════════════════════════

CRON_STATE_DIR = os.path.join(WORKSPACE, "data", "cron_runs")

def load_local_runs(job_id: str) -> List[Dict]:
    """从本地落盘读取运行记录（如果有）"""
    path = os.path.join(CRON_STATE_DIR, f"{job_id}.jsonl")
    if not os.path.exists(path):
        return []
    runs = []
    try:
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    runs.append(json.loads(line))
    except Exception as e:
        log.warning(f"读取本地 runs 失败 {job_id}: {e}")
    return runs

def save_local_run(job_id: str, run: Dict):
    """增量落盘单条运行记录（去重 by runAtMs）"""
    path = os.path.join(CRON_STATE_DIR, f"{job_id}.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    
    # 读取现有
    existing = {}
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        r = json.loads(line)
                        existing[r.get("runAtMs", 0)] = r
        except Exception:
            pass
    
    # 去重合并
    existing[run.get("runAtMs", 0)] = run
    
    # 写回（按时间排序）
    try:
        _bak(path)
        with open(path, "w") as f:
            for r in sorted(existing.values(), key=lambda x: x.get("runAtMs", 0)):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    except Exception as e:
        log.warning(f"落盘本地 run 失败 {job_id}: {e}")


# ══════════════════════════════════════
# 核心检查逻辑
# ══════════════════════════════════════

def _is_delivery_failed(run: Dict) -> bool:
    """单条 run 是否为「半失败」：本体 ok 但投递未送达。
    deliveryStatus 四态：'delivered'=已送达 / 'not-delivered'=投递失败 /
    'not-requested'=未走 gateway 投递（脚本自推，正常） / 'unknown'=旧数据。
    兼容旧字段：deliveryStatus 缺失时看 delivered=False。"""
    ds = run.get("deliveryStatus")
    if ds == "not-delivered":
        return True
    if ds is None and run.get("delivered") is False:
        return True
    return False


def delivery_stats(recent: List[Dict]) -> Dict:
    """统计投递层健康度（纯函数，--selftest 可直接测，不触网）。
    - delivery_failures: 窗口内半失败总次数
    - consecutive_delivery_failures: 从最近一条往回的连续半失败数
      终止条件：error/unknown 状态、一次正常投递（delivered 或 not-requested）。
      unknown 保守停止——旧数据无法判定，宁可漏报不误报。"""
    delivery_failures = sum(
        1 for r in recent if r.get("status") == "ok" and _is_delivery_failed(r)
    )
    consecutive = 0
    for r in sorted(recent, key=lambda x: x.get("runAtMs", 0), reverse=True):
        if r.get("status") != "ok":
            break  # 本体失败交给 consecutive_failures 口径
        if _is_delivery_failed(r):
            consecutive += 1
        else:
            break  # delivered/not-requested/unknown → 停止
    return {
        "delivery_failures": delivery_failures,
        "consecutive_delivery_failures": consecutive,
    }


def analyze_job_health(job_id: str, config: Dict, gw_job: Dict = None) -> Dict:
    """分析单个任务健康度

    数据源优先级：gateway runs(CLI) > 本地 jsonl。
    2026-09-28 新增：用 gateway list 的 lastRunAtMs/nextRunAtMs 做权威陈旧度校验——
    修复「runs 采集链路断 + 本地数据停更 + 7天窗口滑出 → 全部 no_data → 误判正常」
    的监控盲区（实证：该监控 09-18 起实际已盲 10 天，期间一直报"正常"）。
    """
    # 优先从 gateway 获取（最新、权威）
    runs = get_cron_runs(job_id, limit=100)
    if not runs:
        # 回退本地
        runs = load_local_runs(job_id)
    else:
        # 同步落盘本地（增量去重可简化为全量覆盖）
        for r in runs:
            save_local_run(job_id, r)
    
    now = time.time()
    window_start = now - 7 * 24 * 3600  # 7天窗口（覆盖日频任务）
    
    recent = [r for r in runs if r.get("runAtMs", 0) / 1000 >= window_start]

    # ── 权威字段（来自 gateway list，不依赖 runs 历史）──
    gw_last_run_ms = (gw_job or {}).get("lastRunAtMs")
    gw_next_run_ms = (gw_job or {}).get("nextRunAtMs")
    gw_enabled = (gw_job or {}).get("enabled", True)
    gw_last_status = (gw_job or {}).get("lastRunStatus")
    # 调度未推进：计划时间已过 >1h 仍未更新 → 疑似错过计划运行
    missed_schedule = bool(gw_next_run_ms and gw_next_run_ms / 1000 < now - 3600)

    if not recent:
        if gw_last_run_ms and gw_last_run_ms / 1000 >= window_start:
            # runs 采集失败但 gateway 显示近期有运行 → 监控部分失明（不再伪装 no_data）
            status = "partial_data"
            message = "runs 历史不可用，但 gateway 显示近期有运行（监控数据链路部分失效）"
        elif missed_schedule:
            next_txt = f"{datetime.fromtimestamp(gw_next_run_ms/1000):%m-%d %H:%M}" if gw_next_run_ms else "?"
            status = "critical"
            message = f"调度未推进：计划时间 {next_txt} 已过且无任何运行记录"
        elif gw_last_run_ms:
            last_dt = datetime.fromtimestamp(gw_last_run_ms/1000).strftime("%Y-%m-%d %H:%M")
            if gw_enabled:
                status = "critical"
                message = f"7天窗口无运行记录；gateway 最后运行 {last_dt} ({gw_last_status})"
            else:
                status = "healthy"
                message = f"任务已停用；gateway 最后运行 {last_dt}"
        else:
            status = "no_data"
            message = "7天窗口无运行记录且 gateway 无 lastRun 字段"
        return {
            "job_id": job_id,
            "name": config["name"],
            "status": status,
            "message": message,
            "success_rate": None,
            "total_runs": 0,
            "ok_runs": 0,
            "failed_runs": 0,
            "delivery_failures": 0,
            "consecutive_delivery_failures": 0,
            "consecutive_failures": 0,
            "last_run": None,
            "gateway": {"enabled": gw_enabled, "last_status": gw_last_status},
        }
    
    # 成功/失败统计
    ok = [r for r in recent if r.get("status") == "ok"]
    failed = [r for r in recent if r.get("status") == "error"]
    success_rate = len(ok) / len(recent) if recent else 0
    
    # 连续失败数（倒序）
    consecutive_failures = 0
    for r in sorted(recent, key=lambda x: x.get("runAtMs", 0), reverse=True):
        if r.get("status") == "error":
            consecutive_failures += 1
        else:
            break
    
    # ── 2026-11-28 业务口径产物核验（用户批准）─────────────────
    # 背景：盘前/收盘班在数据源劣化日常「进程超时但产物+推送完成」，
    # 纯进程口径把成功班记 error → 假 degraded 刷屏（11-26~28 实证）。
    # 规则：对每个 error 班，若该班对应交易日的产物已落盘且无推送失败标记，
    # 则记为业务成功（business_ok），从 failed/consecutive 口径中剔除。
    artifact_cfg = config.get("artifact_check")
    business_ok_count = 0
    if artifact_cfg:
        from analysis.service import is_trading_day as _itd  # 交易日 SSOT
        remaining_errors = []
        for r in failed:
            run_date = datetime.fromtimestamp(r.get("runAtMs", 0) / 1000).strftime("%Y-%m-%d")
            if not _itd(run_date):
                remaining_errors.append(r)  # 非交易日无产物属正常，不豁免
                continue
            probe = artifact_cfg.get("probe", "").format(date=run_date)
            candidates = [probe] + [a.format(date=run_date) for a in artifact_cfg.get("alt", [])]
            artifact_ok = any(os.path.exists(os.path.join(WORKSPACE, c)) for c in candidates)
            marker = artifact_cfg.get("push_marker")
            push_failed = bool(marker and os.path.exists(os.path.join(WORKSPACE, marker.format(date=run_date))))
            if artifact_ok and not push_failed:
                business_ok_count += 1
            else:
                remaining_errors.append(r)
        failed = remaining_errors
        # 连续失败重算（error 班被豁免后链路中断）
        business_ok_dates = set()
        for r in recent:
            if r.get("status") != "error":
                continue
            rd = datetime.fromtimestamp(r.get("runAtMs", 0) / 1000).strftime("%Y-%m-%d")
            probe = artifact_cfg.get("probe", "").format(date=rd)
            candidates = [probe] + [a.format(date=rd) for a in artifact_cfg.get("alt", [])]
            marker = artifact_cfg.get("push_marker")
            push_failed = bool(marker and os.path.exists(os.path.join(WORKSPACE, marker.format(date=rd))))
            if any(os.path.exists(os.path.join(WORKSPACE, c)) for c in candidates) and not push_failed:
                business_ok_dates.add(rd)
        consecutive_failures = 0
        for r in sorted(recent, key=lambda x: x.get("runAtMs", 0), reverse=True):
            if r.get("status") != "error":
                break
            rd = datetime.fromtimestamp(r.get("runAtMs", 0) / 1000).strftime("%Y-%m-%d")
            if rd in business_ok_dates:
                break  # 豁免班截断连续失败链
            consecutive_failures += 1
        success_rate = (len(ok) + business_ok_count) / len(recent) if recent else 0
    
    last_run = max(recent, key=lambda x: x.get("runAtMs", 0)) if recent else None
    dstats = delivery_stats(recent)
    
    # 判定状态
    if success_rate < config["min_success_rate"]:
        status = "degraded"
    elif consecutive_failures >= config["max_consecutive_failures"]:
        status = "critical"
    elif missed_schedule:
        status = "degraded"  # 近期有运行但调度未推进（疑似错过计划时间）
    else:
        status = "healthy"
    
    return {
        "job_id": job_id,
        "name": config["name"],
        "status": status,
        "success_rate": round(success_rate, 3),
        "total_runs": len(recent),
        "ok_runs": len(ok),
        "failed_runs": len(failed),
        "delivery_failures": dstats["delivery_failures"],
        "consecutive_delivery_failures": dstats["consecutive_delivery_failures"],
        "consecutive_failures": consecutive_failures,
        "last_run": {
            "time": datetime.fromtimestamp(last_run["runAtMs"]/1000).strftime("%Y-%m-%d %H:%M:%S") if last_run else None,
            "status": last_run.get("status") if last_run else None,
            "error": last_run.get("error") if last_run else None,
        } if last_run else None,
        "thresholds": {
            "min_success_rate": config["min_success_rate"],
            "max_consecutive_failures": config["max_consecutive_failures"],
        },
        "message": ("调度未推进" if missed_schedule else ""),
        "gateway": {"enabled": gw_enabled, "last_status": gw_last_status},
    }


# 数据源健康检查子进程隔离硬超时（2026-12-04）。
# 背景：health_check → router.baostock → ensure_login 在 baostock 服务端 EOF 故障时
# 会触发 socketutil.py recv() busy-loop（挂死，超时护栏失效）→ 600s 外层超时连坐整轮。
# 隔离后：单源挂死最多损失 45s，主进程永不挂；配合 bs_session 的 EOF 守卫双保险。
DS_CHECK_TIMEOUT = float(os.getenv("HEALTH_CHECK_DS_TIMEOUT_SEC", "45"))

# 全轮软 deadline（2026-12-04）：超过后跳过剩余 job 级检查，保 JSON/历史落盘必达。
# 预算：7×90s(CLI) + 45s(DS) + 本地检查 ≈ 510s < 600s cron 外层超时。
MAIN_DEADLINE_SECONDS = float(os.getenv("HEALTH_CHECK_DEADLINE_SEC", "180"))

_DS_WORKER_CODE = """
import sys, os, json
WS = os.environ.get(\"WORKSPACE\", \"/Users/duguke/.openclaw/workspace\")
for p in (WS, os.path.join(WS, \"analysis\")):
    if p not in sys.path:
        sys.path.insert(0, p)
try:
    from analysis.data_layer.router import get_router
    h = get_router().health_check()
    print(\"__HEALTH_JSON__\" + json.dumps(h, ensure_ascii=False, default=str))
except Exception as e:
    print(\"__HEALTH_JSON__\" + json.dumps({\"overall\": False, \"worker_error\": f\"{type(e).__name__}: {e}\"}, ensure_ascii=False))
    raise
"""


def check_data_sources() -> Dict:
    """检查关键数据源健康状态（2026-12-04 改为子进程隔离执行）。

    旧实现在主进程内直调 router.health_check()，baostock 登录挂死时
    （EOF busy-loop，超时护栏失效）拖死整轮 600s。现改为：
    - 子进程执行健康检查（独立进程，EOF 守卫随 bs_session import 自动安装）
    - 硬超时 DS_CHECK_TIMEOUT（默认 45s）
    - 失败/超时均返回 overall=False + error 字段（可见告警，不静默）
    """
    # 黑名单短路（2026-12-09）：baostock IP 封禁期内不探测（探测可能延长封禁），
    # 显式标注 degraded-by-ban 而非 false（不污染 overall 告警——sina/akshare 已兜底）
    try:
        sys.path.insert(0, WORKSPACE)
        from analysis.bs_session import get_blacklist_status
        _bl = get_blacklist_status()
    except Exception:
        _bl = None
    if _bl:
        log.warning(f"[BS] IP 黑名单退避期内，跳过探测（first_seen={_bl.get('first_seen')}）")
        return {
            "timestamp": datetime.now().isoformat(),
            "sources": {"sina_realtime": True, "sina_daily": True, "akshare_finance": True,
                        "baostock": False},
            "overall": False,
            "baostock_blacklist": _bl,
            "note": "baostock 封禁退避期内跳过探测；日K已由 sina/pytdx/akshare 兜底",
            "elapsed_sec": 0.0,
        }
    import subprocess
    started = time.time()
    env = {**os.environ, "WORKSPACE": WORKSPACE}
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _DS_WORKER_CODE],
            capture_output=True, text=True, timeout=DS_CHECK_TIMEOUT, env=env,
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
        elapsed = time.time() - started
        marker = "__HEALTH_JSON__"
        health = None
        for line in reversed((proc.stdout or "").splitlines()):
            if line.startswith(marker):
                try:
                    health = json.loads(line[len(marker):])
                except json.JSONDecodeError as je:
                    log.warning(f"数据源 worker JSON 解析失败: {je}")
                break
        if health is not None:
            # worker 返回扁平 dict：{源名: bool, ..., "baostock_session": {...}, 可能 "worker_error": str}
            # 归并为主进程旧形状 {sources: {源名: bool}, overall: bool}（2026-12-04 修正首版 setdefault 误判）
            sources = {k: v for k, v in health.items() if isinstance(v, bool)}
            result = {
                "timestamp": datetime.now().isoformat(),
                "sources": sources,
                "overall": all(sources.values()) if sources else False,
                "elapsed_sec": round(elapsed, 1),
            }
            for extra_key in ("baostock_session", "worker_error"):
                if extra_key in health:
                    result[extra_key] = health[extra_key]
            return result
        # 无标记输出：worker 异常退出
        err_tail = ((proc.stderr or "")[-300:] or f"退出码 {proc.returncode}").strip()
        log.warning(f"数据源健康检查 worker 异常({elapsed:.1f}s): {err_tail}")
        return {
            "timestamp": datetime.now().isoformat(),
            "sources": {}, "overall": False,
            "error": f"worker 异常: {err_tail}", "elapsed_sec": round(elapsed, 1),
        }
    except subprocess.TimeoutExpired:
        elapsed = time.time() - started
        log.warning(f"数据源健康检查子进程硬超时({DS_CHECK_TIMEOUT:.0f}s)——单源挂死已隔离，不再拖死整轮")
        return {
            "timestamp": datetime.now().isoformat(),
            "sources": {}, "overall": False,
            "error": f"worker 硬超时 {DS_CHECK_TIMEOUT:.0f}s（单点挂死已隔离）",
            "elapsed_sec": round(elapsed, 1),
        }
    except Exception as e:
        log.warning(f"数据源健康检查失败: {type(e).__name__}: {e}")
        return {
            "timestamp": datetime.now().isoformat(),
            "sources": {}, "overall": False, "error": f"{type(e).__name__}: {e}",
        }


def should_alert(job_id: str, status: str) -> bool:
    """判断是否需要告警（冷却期去重）"""
    if status not in ("degraded", "critical", "warning"):
        return False
    
    alert_file = os.path.join(CRON_STATE_DIR, f"_alert_{job_id}.json")
    now = time.time()
    
    if os.path.exists(alert_file):
        try:
            with open(alert_file, "r") as f:
                data = json.load(f)
            last_alert = data.get("last_alert_ts", 0)
            if now - last_alert < ALERT_COOLDOWN_HOURS * 3600:
                return False
        except Exception:
            pass
    
    # 记录告警时间
    try:
        os.makedirs(CRON_STATE_DIR, exist_ok=True)
        _bak(alert_file)
        with open(alert_file, "w") as f:
            json.dump({"last_alert_ts": now, "status": status}, f)
    except Exception:
        pass
    
    return True


def send_alert(message: str):
    """发送告警（尝试多种渠道）"""
    # 2026-12-04: 移除 sessions_send 尝试——本脚本在 isolated cron 的无网络/无模块上下文中
    # import sessions_send 必抛异常且无界等待，是 12-04 连续 4 次 600s 超时的嫌疑点之一。
    # 告警统一走 Telegram；失败则落盘。
    # 1. 尝试 Telegram（如果配置了）
    try:
        from send_telegram import send_telegram
        send_telegram(message)
        log.info("告警已通过 Telegram 发送")
        return True
    except Exception as e:
        log.debug(f"Telegram 发送失败: {e}")
    
    # 3. 至少落盘
    alert_log = os.path.join(CRON_STATE_DIR, "_alerts.log")
    try:
        with open(alert_log, "a") as f:
            f.write(f"{datetime.now().isoformat()} | {message}\n")
    except Exception:
        pass
    
    log.warning(f"告警仅落盘: {message}")
    return False


def main():
    t_main = time.time()
    log.info("=== Cron 健康度检查开始 ===")
    
    os.makedirs(CRON_STATE_DIR, exist_ok=True)
    
    # 1. 检查各监控任务
    job_results = {}
    alerts = []
    deadline_hit = False
    
    # gateway 权威清单（lastRunAtMs/nextRunAtMs 用于陈旧度校验，不依赖 runs 历史）
    gw_jobs_index = {j.get("id"): j for j in cron_list()}
    log.info(f"[阶段计时] cron_list 耗时 {time.time()-t_main:.1f}s")
    if not gw_jobs_index:
        # 监控数据链路整体失效（CLI+HTTP 均不可用）——这正是曾静默 10 天的元故障，必须响
        send_alert("🚨 [Cron健康告警] 监控数据链路失效：gateway 任务清单获取失败（CLI+HTTP 均不可用），本次检查结果不可信")
    log.info(f"gateway 任务清单: {len(gw_jobs_index)} 个")
    
    for job_id, config in MONITORED_JOBS.items():
        # 2026-12-04 全轮 deadline：超时后跳过剩余 job 检查，保 JSON/历史落盘必达
        if time.time() - t_main > MAIN_DEADLINE_SECONDS:
            deadline_hit = True
            log.warning(f"[阶段计时] 全轮 deadline({MAIN_DEADLINE_SECONDS:.0f}s) 已过，跳过剩余 job 检查 "
                        f"(未检: {config['name']})")
            alerts.append({"job_id": "deadline", "message":
                f"⏱️ [Cron健康检查] 全轮 deadline({MAIN_DEADLINE_SECONDS:.0f}s) 已过，本次仅覆盖部分 job "
                f"（数据链路可能拥塞；已保产物检查与落盘）", "level": "warning"})
            break
        # 2026-11-18: job 重建后 id 会变——配置 id 不在 gateway 清单时，按 name_hint 重映射
        # （MCP_AUTHORIZATION_RETIRED 的唯一修复是删旧建新，监控侧必须跟随新 id，否则拿旧 runs
        #  历史 + gw_job=None 持续报 degraded 假告警）
        t_job = time.time()
        eff_id = job_id
        gw_job = gw_jobs_index.get(job_id)
        if gw_job is None and config.get("name_hint"):
            for cand in gw_jobs_index.values():
                if config["name_hint"] in (cand.get("name"), cand.get("displayName")):
                    eff_id, gw_job = cand.get("id"), cand
                    log.info(f"  {config['name']}: 配置 id {job_id[:8]} 已不存在，按 name_hint 重映射到 {eff_id[:8]} ({cand.get('name')})")
                    break
        result = analyze_job_health(eff_id, config, gw_job)
        result["job_id"] = job_id  # 键与告警冷却键保持用配置 id，重建后不漂移
        job_results[job_id] = result
        
        log.info(f"  {config['name']}: {result['status']} "
                 f"(成功率={result['success_rate']}, 连续失败={result['consecutive_failures']}, "
                 f"半失败={result['delivery_failures']}/连续={result['consecutive_delivery_failures']}, "
                 f"总运行={result['total_runs']}) [阶段计时] {time.time()-t_job:.1f}s")
        
        if should_alert(job_id, result["status"]):
            rate_str = f"{result['success_rate']:.1%}" if result.get("success_rate") is not None else "N/A"
            msg = (f"🚨 [Cron健康告警] {config['name']} 状态异常\n"
                   f"状态: {result['status']} - {result.get('message', '')}\n"
                   f"成功率: {rate_str} (阈值 {config['min_success_rate']:.0%})\n"
                   f"连续失败: {result['consecutive_failures']} (阈值 {config['max_consecutive_failures']})\n"
                   f"最近运行: {result['last_run']}")
            alerts.append({"job_id": job_id, "message": msg, "level": "critical" if result["status"] == "critical" else "warning"})
            send_alert(msg)

        # 投递层半失败独立告警（2026-10-17）：本体 ok 但连续未送达
        if (result.get("consecutive_delivery_failures", 0) >= DELIVERY_ALERT_MIN_CONSEC
                and should_alert(f"{job_id}__delivery", "warning")):
            msg = (f"⚠️ [Cron投递告警] {config['name']} 连续 {result['consecutive_delivery_failures']} 次「本体成功但投递未送达」\n"
                   f"7天窗口半失败: {result['delivery_failures']} 次\n"
                   f"本体正常（成功率不受影响）；疑似 TLS 潮汐窗 / gateway announce 传输层持续拦截\n"
                   f"最近运行: {result['last_run']}")
            alerts.append({"job_id": job_id, "message": msg, "level": "warning"})
            send_alert(msg)
    
    # 2. 检查数据源（2026-12-04 起子进程隔离，单源挂死最多损失 DS_CHECK_TIMEOUT 秒）
    ds_health = check_data_sources()
    log.info(f"[阶段计时] 数据源检查耗时 {time.time()-t_main:.1f}s (累计) | "
             f"健康: {ds_health['overall']} | 详情: {ds_health.get('sources', {})}")
    
    if not ds_health["overall"] and should_alert("data_sources", "degraded"):
        msg = f"🚨 [数据源告警] 关键数据源不可用\n详情: {json.dumps(ds_health.get('sources', {}), ensure_ascii=False)}"
        alerts.append({"job_id": "data_sources", "message": msg, "level": "critical"})
        send_alert(msg)
    
    # 2.5 产物存在性检查（2026-10-21 新增：status=ok ≠ 产物存在）
    products_missing = missing_products()
    for item in products_missing:
        key = f"product_{item['product']}"
        if should_alert(key, "critical"):
            msg = (f"🚨 [产物缺失告警] 交易日产物未生成：{item['product']}\n"
                   f"期望路径: {item['expected']}\n"
                   f"门时 {item['gate']} 后应存在；cron 层可能显示 ok\n"
                   f"（假 ok 第三变体：agentTurn 模型未执行命令即结束，10-17/10-21 实证）\n"
                   f"处置: 查该 job isolated session transcript + data/runtime/agent_runs/ 当日 run 文件")
            alerts.append({"job_id": key, "message": msg, "level": "critical"})
            send_alert(msg)
    log.info(f"产物存在性: {'缺失 ' + str(len(products_missing)) + ' 项' if products_missing else 'OK'}")

    # 3. 汇总报告
    summary = {
        "timestamp": datetime.now().isoformat(),
        "elapsed_sec": round(time.time() - t_main, 1),
        "deadline_hit": deadline_hit,
        "jobs": job_results,
        "data_sources": ds_health,
        "products_missing": products_missing,
        "alerts_triggered": len(alerts),
        "alert_details": alerts,
    }
    
    # 输出 JSON（cron capture）
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    
    # 落盘历史
    hist_file = os.path.join(CRON_STATE_DIR, f"health_check_{datetime.now().strftime('%Y%m%d')}.jsonl")
    try:
        with open(hist_file, "a") as f:
            f.write(json.dumps(summary, ensure_ascii=False) + "\n")
    except Exception:
        pass
    
    log.info(f"=== Cron 健康度检查完成，总耗时 {time.time()-t_main:.1f}s，触发 {len(alerts)} 条告警 ===")
    
    # 非零退出码表示有告警（可被外层监控感知）
    sys.exit(1 if alerts else 0)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        # 对抗性自测 delivery_stats（不触网，套用 guard --selftest 惯例）
        def _r(status, run_at, ds=None, delivered=None):
            return {"status": status, "runAtMs": run_at, "deliveryStatus": ds, "delivered": delivered}
        cases = [
            ("全 delivered -> 0/0", [_r("ok", 3, "delivered"), _r("ok", 2, "delivered")], 0, 0),
            ("not-requested(脚本自推) 不算半失败", [_r("ok", 3, "not-requested"), _r("ok", 2, "not-requested")], 0, 0),
            ("单次半失败 -> 1/1", [_r("ok", 3, "not-delivered"), _r("ok", 2, "delivered")], 1, 1),
            ("连续2次半失败 -> 2/2 触发线", [_r("ok", 3, "not-delivered"), _r("ok", 2, "not-delivered"), _r("ok", 1, "delivered")], 2, 2),
            ("成功投递打断连续计数", [_r("ok", 3, "delivered"), _r("ok", 2, "not-delivered"), _r("ok", 1, "delivered")], 1, 0),
            ("error 打断连续计数(交给本体口径)", [_r("error", 3), _r("ok", 2, "not-delivered"), _r("ok", 1, "not-delivered")], 2, 0),
            ("旧字段 delivered=False 兼容", [_r("ok", 3, None, False)], 1, 1),
            ("unknown 状态保守停止", [_r("ok", 3, "unknown"), _r("ok", 2, "not-delivered")], 1, 0),
            ("空列表 -> 0/0", [], 0, 0),
        ]
        failed = 0
        for name, runs, exp_f, exp_c in cases:
            got = delivery_stats(runs)
            ok = got["delivery_failures"] == exp_f and got["consecutive_delivery_failures"] == exp_c
            print(f"{'OK ' if ok else 'NG '} {name}: got={got} 期望=({exp_f},{exp_c})")
            failed += 0 if ok else 1

        # missing_products 纯函数自测（2026-10-21 新增；不触网：显式注入 now/trading_day/exists_fn/mtime_fn）
        from datetime import datetime as _dt
        _no = lambda p: False   # 模拟全部缺失
        _yes = lambda p: True   # 模拟全部存在
        def _mtime_missing(p):
            raise OSError(p)
        def _mtime_fresh(p):
            # 按产物分派「当日新鲜」mtime（均晚于各自 fresh_after）
            return _dt(2026, 10, 21, 8, 31).timestamp() if "outlook" in p else _dt(2026, 10, 21, 9, 1).timestamp()
        def _mtime_stale(p):
            return _dt(2026, 10, 20, 18, 30).timestamp()  # 昨日 mtime -> 陈旧
        cases2 = [
            ("非交易日 -> 永不告警", _dt(2026, 10, 17, 8, 0), False, _no, _mtime_fresh, 0),
            ("交易日门时前(05:00) -> 跳过", _dt(2026, 10, 21, 5, 0), True, _no, _mtime_missing, 0),
            ("交易日 08:00 全缺 -> 1 项（仅盘前门已过）", _dt(2026, 10, 21, 8, 0), True, _no, _mtime_missing, 1),
            ("交易日 08:00 全在 -> 0 项", _dt(2026, 10, 21, 8, 0), True, _yes, _mtime_fresh, 0),
            ("交易日 12:00 全缺 -> 5 项", _dt(2026, 10, 21, 12, 0), True, _no, _mtime_missing, 5),
            ("交易日 12:00 全在 -> 0 项", _dt(2026, 10, 21, 12, 0), True, _yes, _mtime_fresh, 0),
            ("交易日 12:00 mtime 陈旧 -> 2 项（mtime 类）", _dt(2026, 10, 21, 12, 0), True, _yes, _mtime_stale, 2),
            ("交易日 20:00 全缺 -> 8 项（2026-12-09 补收盘全池扫描后）", _dt(2026, 10, 21, 20, 0), True, _no, _mtime_missing, 8),
        ]
        failed2 = 0
        for name, now_arg, td_arg, ex_fn, mt_fn, exp in cases2:
            got = missing_products(now=now_arg, trading_day=td_arg, exists_fn=ex_fn, mtime_fn=mt_fn)
            ok = len(got) == exp
            print(f"{'OK ' if ok else 'NG '} {name}: got={len(got)} 期望={exp}")
            failed2 += 0 if ok else 1
        print(f"自测结果: {'PASS' if (failed + failed2) == 0 else 'FAIL'} "
              f"(delivery {len(cases)} 例 + product {len(cases2)} 例, {failed + failed2} 失败)")
        sys.exit(1 if (failed + failed2) else 0)
    main()
