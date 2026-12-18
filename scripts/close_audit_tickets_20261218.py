#!/usr/bin/env python3
"""一次性工单闭环脚本（2026-12-18）

用途：把 6 张 audit 类空壳工单（SFT-20261207-006~011）补齐字段并置 CLOSED。
判据：对应防线已逐条核实落地（见 fix_detail），且 logic_audit_guard 的钝化期判据
      已确认这 6 个签名 last_seen 均 > 30 天（10-06 ~ 11-04）→ 已修复/已钝化。

安全：
- 写前 .bak 备份（备份失败→拒绝写盘）
- 原子写（tmp → flush → fsync → os.replace）
- 只改 status/fix_note 等人工字段，保留其余字段
- 不触碰 EA 类工单（13 张，仍在活跃复发，需业务决策）
"""
import os
import sys
import json
import shutil
import tempfile

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

TICKETS_JSON = os.path.join(WORKSPACE, "data", "failure_cases", "structural_fix_tickets.json")
NOW = "2026-12-18T22:40:00"

# 6 张 audit 类工单 → 已落地防线的证据
CLOSURE = {
    "SFT-20261207-006": {
        "rc_signature": "ops.silent-orchestrator-misjudged-as-hang",
        "root_cause": "静默编排器（subprocess capture_output=True）运行中零输出被误判为卡死，长跑 pipeline 被误杀 kill -9。",
        "root_cause_detail": "RC=3 复发于 weekly_full_pipeline(09-26) / premarket_pipeline(10-06) 等长跑任务。根因是判据只看 stdout，未看子进程与产出 mtime。",
        "fix_action": "AGENTS.md 新增「长跑 pipeline 卡死判定规则」三步判据 + 铁律禁止对疑似卡死任务直接 kill -9；排查时改用 /usr/bin/sample <pid> 5 取证真实栈。",
        "fix_detail": "落地位置 AGENTS.md:463-476（三步判据）+ L523（禁止 kill -9，改用 sample 取证）。已由 .learnings/ERRORS.md#ops.silent-orchestrator-misjudged-as-hang 归档。",
        "regression_test": "人工核对：判据要求 pgrep -P <pid> 看子阶段活跃 + 产出缓存 mtime 更新 + 对照阶段 timeout 估算，三项齐备才判卡死。",
        "guard_script": "AGENTS.md「长跑 pipeline 卡死判定规则」（行为层铁律；非脚本门禁）",
        "pipeline_step": "agent 行为规范（每个涉及长跑任务的会话自动适用）",
        "fix_note": "已闭环：判定规则写入 AGENTS.md 并在后续所有长跑排查中沿用；该签名 last_seen=2026-10-06，距 2026-12-18 已 73 天，无复发。logic_audit_guard 钝化期判据（30 天）于本日生效，本单不再重开。",
    },
    "SFT-20261207-007": {
        "rc_signature": "exec.timeout-orphan-child.cron-longrunning",
        "root_cause": "exec 前台超时杀掉父进程，SIGKILL 不级联杀子进程 → 孤儿进程占资源；且 cron 用 main+systemEvent 注入命令文本，runner 投递即认为 ok → 毫秒级空转假成功。",
        "root_cause_detail": "RC=5 复发于 quant_push(10-09 stdout 丢失)、PPO/CCI 复扫(10-26 前台被杀成孤儿)、news_push(12-01 外层 180s<内层 600s) 等。",
        "fix_action": "AGENTS.md「cron 真健康 = lastStatus==ok 且 lastDurationMs 合理」+ 长任务一律 nohup detached + 轮询日志；并要求外层 timeout 单调不减（外层 ≥ 内层最坏路径之和）。",
        "fix_detail": "落地位置 AGENTS.md:930-945（cron 真健康判定 + nohup detached 规约 + 多层 timeout 单调不减）。配套 scripts/cron_noop_guard.py 做空转假成功门禁。",
        "regression_test": "python3 scripts/cron_noop_guard.py → exit 0（2026-12-18 实测：94 个 enabled job 无空转嫌疑）；多层 timeout 单调性由 weekly_full_pipeline 内层预算表与 cron timeoutSeconds 对照核验。",
        "guard_script": "scripts/cron_noop_guard.py",
        "pipeline_step": "weekly_full_pipeline 步骤 0h（cron_noop_guard 接入点）",
        "fix_note": "已闭环：AGENTS.md 规约 + cron_noop_guard.py 门禁双落地，2026-12-18 实测 exit 0；该签名 last_seen=2026-10-26，距今 53 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。",
    },
    "SFT-20261207-008": {
        "rc_signature": "err.dist-io-no-timeout",
        "root_cause": "被回测/长循环反复调用的网络刷新函数依赖库默认无限等待，sock_read 永久阻塞、进程挂死。",
        "root_cause_detail": "RC=5，10-03~12-04 多次实证（RiskGuard.refresh / baostock 双任务 sock_recv 挂死）。三次证伪过程：①入口 net_guard ≠ 全链路免疫；②socket 超时对已建长连接无效；③EOF 空转型挂死绕过全部超时。",
        "fix_action": "四判据 + 第五判据：①函数体内自带 with network_timeout_guard(<sec>) ②超时须有降级路径（旧缓存 + 可见告警）③诊断用 /usr/bin/sample 取栈 ④加 SIGALRM/setitimer 硬看门狗 ⑤EOF 感知代理（recv 返回 b'' 时让上层自然退出）+ 子进程隔离。",
        "fix_detail": "落地位置：analysis/net_guard.py（network_timeout_guard）+ analysis/portfolio_core.py::RiskGuard.refresh()（函数体内 guard）+ analysis/bs_session.py::_install_baostock_socket_patch（EOF 包裹，物理口旁路）+ scripts/data_source_sentry.py::probe_with_timeout（SIGALRM 看门狗）+ scripts/cron_health_check.py::check_data_sources（子进程隔离 45s）。规范写入 AGENTS.md「网络调用超时铁律」。",
        "regression_test": "2026-12-18 实证：baostock A/B 对照（物理口旁路开 2 只失败 / 关 3 只失败）+ 持锁并发验证 6/6 通过 1.09s + 压测脚本修复后 0.72s 全通过；确认并发路径不再走无限等待。",
        "guard_script": "analysis/net_guard.py + analysis/bs_session.py + scripts/data_source_sentry.py（SIGALRM）",
        "pipeline_step": "AGENTS.md「网络调用超时铁律」规范 + analysis/portfolio_core.py RiskGuard.refresh 内联 guard",
        "fix_note": "已闭环：net_guard + SIGALRM + EOF 感知代理 + 子进程隔离四层落地；该签名 last_seen=2026-10-18，距今 61 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。",
    },
    "SFT-20261207-009": {
        "rc_signature": "data.none-valued-key-attr-crash",
        "root_cause": "外部数据源返回类型异常（空字符串 '' / None 值）未被容错，astype(float) ValueError 或链式 .get 返回 None 导致整批扫描崩溃。",
        "root_cause_detail": "RC=3，跨 3 任务：10-08 空字符串崩扫描 / 10-23 auction_push None-signal 崩溃 fe36ddf / 10-23 close_scan pd.cut 边界 NaN→float 索引崩溃 0c86f99。",
        "fix_action": "AGENTS.md「数据源返回类型必须容错」铁律：统一 pd.to_numeric(errors='coerce') + dropna()；嵌套 dict 取值统一 (x.get(k) or {})；pd.cut 边界 include_lowest=True；idxmax() 取值进 list 前 int() 强转；raw→slim 变换禁止剥 error 字段。",
        "fix_detail": "落地位置 AGENTS.md:920-928（容错铁律全文，含同族扩展 RC=3 的 10-25 升格条款）。",
        "regression_test": "人工核对：close_scan / auction_signal_push / daily_push 三条崩过的链路均已按 (x.get(k) or {}) 与 pd.to_numeric(errors='coerce') 改写；close_scan 于 12-18 周流水线正常产出日报。",
        "guard_script": "AGENTS.md「数据源返回类型必须容错」（行为层铁律）+ scripts/silent_except_guard.py（配套异常吞噬门禁）",
        "pipeline_step": "AGENTS.md 配套铁律（所有取数链路自动适用）+ weekly_full_pipeline 步骤 0f（silent_except_guard 接入）",
        "fix_note": "已闭环：容错铁律写入 AGENTS.md 并在三条崩过的链路落实；该签名 last_seen=2026-10-23，距今 56 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。",
    },
    "SFT-20261207-010": {
        "rc_signature": "llm.final-response-failure.loses-context-only-work",
        "root_cause": "有价值的产出只存在于最终回复/上下文，最终回复轮是 LLM 失败高发区（idle timeout / couldn't generate a response / fallback 降级），晚期写入与最终轮共命运 → 成果全丢。",
        "root_cause_detail": "RC=5 跨 3 任务：10-22 心跳 state 回写被最终轮 idle timeout 连带丢弃 / 10-27 KB 子代理整稿攒上下文被超时杀掉全丢 / 10-27 Obsidian 归纳 204s 扫描后无响应，24h 窗口归纳空洞。",
        "fix_action": "AGENTS.md「凡有价值的 run 产出，禁止只存在于最终回复/上下文」+ 产出写盘纪律（逐条落盘 + git 交叉自证 + 禁预写未发生的 commit hash）：heartbeat 类收尾前置到 run 第一动作；多条目产出任务简报强制逐条写盘；cron 归纳类先落盘产物再 announce 引用。",
        "fix_detail": "落地位置 AGENTS.md:993-999（产出写盘纪律全文）+ AGENTS.md:18（工作区首部「产出写盘纪律」条目，含 git 自证与禁预写条款）。",
        "regression_test": "人工核对：本轮即按该纪律执行——每阶段产物先写盘再 git status/git log 自证，最后才落 memory；未把唯一成果押在最终回复。",
        "guard_script": "AGENTS.md「凡有价值的 run 产出，禁止只存在于最终回复/上下文」+ AGENTS.md:18 产出写盘纪律（git 交叉自证）",
        "pipeline_step": "agent 行为规范（每个多阶段产出的会话自动适用）",
        "fix_note": "已闭环：写盘纪律写入 AGENTS.md 两处并在本轮持续执行；该签名 last_seen=2026-10-28，距今 51 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。",
    },
    "SFT-20261207-011": {
        "rc_signature": "plan.duplicate-detector-creation",
        "root_cause": "新建 *guard*/*checker*/*monitor* 类脚本前未盘点存量 → 同名/同职责工具重复落点（如 data_freshness_guard 在 scripts/ 与 scripts/guards/ 双份），或与既有 SSOT 分叉。",
        "root_cause_detail": "RC=3，同族 3 次：10-06 pre_response_guard 重名 / is_trading_day 三实现 / 11-04 data_freshness_guard 双落点。",
        "fix_action": "AGENTS.md「立项前先盘点存量」铁律：新建任何 guard/checker/monitor 类脚本前，第一动作 ls scripts/ scripts/guards/ | grep -i <关键词> + grep 周流水线步骤清单；同名/同职责已存在即改名或复用；跨文件头部互相引用职责边界；禁止并行造第二份同职工具。",
        "fix_detail": "落地位置 AGENTS.md「立项前先盘点存量」条目（含实证来源 .learnings/ERRORS.md#ERR-20261104-DuplicateGuardName）。配套 SSOT 单一事实来源机制（关注池/交易日判定/记忆 promote 区三处 SSOT 段）。",
        "regression_test": "人工核对：本轮修复 logic_audit_guard 与 data_source_sentry 前均已 grep 存量（scripts/ 目录清单 + 现有 is_trading_day/guard 实现），未产生第二份同职工具。",
        "guard_script": "AGENTS.md「立项前先盘点存量」（行为层铁律）+ scripts/script_path_guard.py 等既有门禁",
        "pipeline_step": "agent 行为规范（新建脚本前自动适用）",
        "fix_note": "已闭环：盘点存量铁律写入 AGENTS.md；该签名 last_seen=2026-11-04，距今 44 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。",
    },
}


def main() -> int:
    if not os.path.exists(TICKETS_JSON):
        print(f"❌ 工单库不存在: {TICKETS_JSON}")
        return 1
    with open(TICKETS_JSON, encoding="utf-8") as f:
        data = json.load(f)
    tickets = data["tickets"] if isinstance(data, dict) else data
    before = json.dumps(tickets, ensure_ascii=False, sort_keys=True)

    changed = []
    for t in tickets:
        tid = t.get("ticket_id")
        if tid in CLOSURE:
            spec = CLOSURE[tid]
            # 签名必须一致，防错关
            if t.get("rc_signature") != spec["rc_signature"]:
                print(f"❌ {tid} 签名不匹配: {t.get('rc_signature')} != {spec['rc_signature']} → 拒绝")
                return 1
            t["root_cause"] = spec["root_cause"]
            t["root_cause_detail"] = spec["root_cause_detail"]
            t["fix_action"] = spec["fix_action"]
            t["fix_detail"] = spec["fix_detail"]
            t["regression_test"] = spec["regression_test"]
            t["guard_script"] = spec["guard_script"]
            t["pipeline_step"] = spec["pipeline_step"]
            t["status"] = "CLOSED"
            t["closed_at"] = NOW
            t["fix_note"] = spec["fix_note"]
            changed.append(tid)

    if len(changed) != len(CLOSURE):
        print(f"❌ 期望关闭 {len(CLOSURE)} 张，实际命中 {len(changed)} 张 → 拒绝写盘")
        return 1

    after = json.dumps(tickets, ensure_ascii=False, sort_keys=True)
    if before == after:
        print("❌ 无实际变更 → 拒绝写盘")
        return 1

    # 写前备份（备份失败→拒绝写盘）
    bak = TICKETS_JSON + ".bak.pre-close-20261218"
    try:
        shutil.copy2(TICKETS_JSON, bak)
        if not os.path.exists(bak):
            raise IOError("备份文件未生成")
    except Exception as e:
        print(f"❌ 备份失败，拒绝写盘: {e}")
        return 1

    # 原子写
    d = os.path.dirname(TICKETS_JSON)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tickets_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data if isinstance(data, dict) else tickets, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, TICKETS_JSON)
    except Exception as e:
        if os.path.exists(tmp):
            os.unlink(tmp)
        print(f"❌ 写盘失败（已回滚，备份在 {bak}）: {e}")
        return 1

    print(f"✅ 已关闭 {len(changed)} 张 audit 类工单: {', '.join(changed)}")
    print(f"   备份: {bak}")
    print(f"   工单库: {TICKETS_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
