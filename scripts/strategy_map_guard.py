#!/usr/bin/env python3
"""策略映射 / 关注池口径一致性门禁 (strategy_map_guard.py)
==============================================================
背景 (2026-09-27):
    关注池口径在 4 处共存，曾出现「代码已是 35 只、文档还写 27 只」的
    静默不一致，导致人工按旧清单判断（误以为回测范围有污染）。
    按 AGENTS.md「教训 → 三层防线」铁律，固化为可执行门禁：
    ①文档强制模板 (TOOLS.md) ②本脚本 (退出码 0/1) ③接入周六流水线 + 周审计

检查项 (任一不一致 => exit 1):
    A. data/adaptive_strategy_map.json  key 集合 == fib_extension_scan.WATCHLIST
    B. analysis_summary_all.md 中的股票集合 ⊆ WATCHLIST 且数量 == len(WATCHLIST)
    C. memory/watchlist.md 头部声明的只数 == len(WATCHLIST)
    D. MEMORY.md 的 "Definitive - N stocks" 声明 == len(WATCHLIST)
    E. 消费端脚本(WATCHLIST_CONSUMER_SCRIPTS) STOCKS 不得硬编码 6 位代码清单
       (2026-10-16 adaptive_dual 38 vs 36 漂移事故：多福莱特/奔图/中船汉光，缺翰宇)

用法:
    python3 scripts/strategy_map_guard.py            # 检查，违规 exit 1
    python3 scripts/strategy_map_guard.py --quiet    # 只在失败时输出
"""
import os
import re
import sys
import json

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

MAP_FILE = os.path.join(WORKSPACE, "data", "adaptive_strategy_map.json")
SUMMARY_MD = os.path.join(WORKSPACE, "analysis_summary_all.md")
WATCHLIST_MD = os.path.join(WORKSPACE, "memory", "watchlist.md")
MEMORY_MD = os.path.join(WORKSPACE, "MEMORY.md")

# E. 声明「清单 == WATCHLIST」的消费端脚本（对齐后纳入此清单受守卫保护）
# 2026-12-18 新增：scripts/update_data_lake_incremental.py（原先 W36 硬编码 36 只漏 300470，
#   导致新票在两个数据湖都无文件）—— W36 字典块硬编码检测已同步扩展（见 _extract_stocks_block）。
WATCHLIST_CONSUMER_SCRIPTS = ["analysis/adaptive_dual.py", "analysis/backtest_strategies.py", "analysis/param_tune.py",
                               "analysis/news_monitor.py", "data/news/daily_news_reader.py", "analysis/service.py",
                               "scripts/update_data_lake_incremental.py",
                               "analysis/quick_financial.py", "analysis/get_financial.py",
                               "scripts/fill_missing_stock_csv.py", "scripts/refresh_stock_data.py",
                               # 2026-12-18 新增：run_analysis.py 内嵌 26 只（含池外票 300827/601865，
                               #   且漏 11 只池内票）；analyze_all_stocks.py 内嵌 37 只（注释却写 35 只）
                               #   —— 两者均改为从 WATCHLIST 派生，现纳入守卫保护。
                               "run_analysis.py", "analyze_all_stocks.py"]


def load_watchlist():
    """从权威源 fib_extension_scan.WATCHLIST 读取关注池。"""
    from analysis.fib_extension_scan import WATCHLIST
    return set(WATCHLIST.keys())


def check_map(watch: set):
    """A. 策略映射 key 集合 == WATCHLIST"""
    if not os.path.exists(MAP_FILE):
        return [f"❌ {MAP_FILE} 不存在"]
    with open(MAP_FILE, encoding="utf-8") as f:
        m = json.load(f)
    mk = set(m.keys())
    errs = []
    if mk - watch:
        errs.append(f"  映射含非关注池股票 (MAP-ONLY): {sorted(mk - watch)}")
    if watch - mk:
        errs.append(f"  关注池股票缺策略映射 (WATCHLIST-ONLY): {sorted(watch - mk)}")
    if errs:
        errs.insert(0, f"❌ [A] adaptive_strategy_map.json ({len(mk)}只) != WATCHLIST ({len(watch)}只)")
        return errs
    return []


def check_summary(watch: set):
    """B. analysis_summary_all.md 股票集合 == WATCHLIST"""
    if not os.path.exists(SUMMARY_MD):
        return [f"❌ {SUMMARY_MD} 不存在"]
    codes = set()
    with open(SUMMARY_MD, encoding="utf-8") as f:
        for line in f:
            mt = re.match(r"^\|\s*(\d{6})\s*\|", line)
            if mt:
                codes.add(mt.group(1))
    errs = []
    if codes - watch:
        errs.append(f"  含非关注池股票: {sorted(codes - watch)}")
    if watch - codes:
        errs.append(f"  缺少股票: {sorted(watch - codes)}")
    if errs:
        errs.insert(0, f"❌ [B] analysis_summary_all.md ({len(codes)}只) != WATCHLIST ({len(watch)}只)")
        return errs
    return []


def check_declared_count(path: str, pattern: str, watch: set, label: str):
    """C/D. 声明只数 == WATCHLIST 大小, 且文档清单段的股票代码集合 == WATCHLIST.

    2026-09-27 加强: 旧版只比数字, 软不一致(数量凑对但名单含幽灵股/漏真股)会漏报.
    """
    if not os.path.exists(path):
        return [f"❌ {path} 不存在"]
    with open(path, encoding="utf-8") as f:
        content = f.read()
    errs = []
    mt = re.search(pattern, content)
    if not mt:
        return [f"⚠️ [{label}] {os.path.basename(path)} 未找到只数声明 (跳过)"]
    declared = int(mt.group(1))
    if declared != len(watch):
        errs.append(f"❌ [{label}] {os.path.basename(path)} 声明 {declared} 只 != WATCHLIST {len(watch)} 只")

    # 集合校验: 只取"清单行"里的代码, 避免历史/说明文字里的旧代码误报
    # - MEMORY.md: 只取 "*   **板块:**" 开头的清单行, 跳过 Note 段
    # - watchlist.md: 取 Tier 表格行 "| 代码 | 名称 |"
    if os.path.basename(path) == "MEMORY.md":
        seg = content[mt.end():]
        nxt = re.search(r"\n##\s", seg)
        if nxt:
            seg = seg[: nxt.start()]
        # 只保留"持仓清单行": 以 "*   **" 开头 + 含(6位代码),
        # 且排除 Note / 含"撤除|移除|清空"的历史说明行(否则历史代码误报)
        skip_words = ("撤除", "移除", "清空", "NOTE", "Note")
        lines = []
        for l in seg.splitlines():
            st = l.strip()
            if not (st.startswith("*   **") and "(" in l):
                continue
            if any(w in l for w in skip_words):
                continue
            lines.append(l)
        seg = "\n".join(lines)
    elif os.path.basename(path) == "watchlist.md":
        lines = [l for l in content.splitlines() if re.match(r"^\|\s*\d{6}\s*\|", l)]
        seg = "\n".join(lines)
    else:
        seg = content
    codes = set(re.findall(r"(?<!\d)(\d{6})(?!\d)", seg))
    extra = codes - watch
    missing = watch - codes
    if extra:
        errs.append(f"❌ [{label}] {os.path.basename(path)} 含非关注池代码: {sorted(extra)}")
    if missing:
        errs.append(f"❌ [{label}] {os.path.basename(path)} 缺少关注池代码: {sorted(missing)}")
    return errs


def _extract_stocks_blocks(src: str) -> list:
    """提取源码中**所有**顶层清单字面量块（单行推导式或跨行字面量均支持）。

    支持两种形式：
      1. 方括号列表：`STOCKS = [ ... ]` / `WATCHLIST = [ ... ]`
      2. 花括号字典：`W36 = { ... }`（2026-12-18 新增——update_data_lake_incremental
         原用 `W36 = { '600030': 'sh.600030', ... }` 硬编码 36 只，漏 300470）

    ⚠️ 必须返回**全部**块而非首个：2026-12-18 反向测试实证——只取首个块时，
    文件末尾追加的第二个硬编码块永远看不到，回归注入逃过门禁（exit 0 假绿）。
    收集所有块，任一含硬编码即违规。

    对抗自测教训（2026-10-16）：闭合后必须复位 in_block，否则恒返回空、
    E 检查形同虚设（漏报硬编码）。以行尾 ']' / '}' 作为块闭合判据。
    """
    lines = src.splitlines()
    blocks, out, in_block, closer = [], [], False, None
    for l in lines:
        if not in_block:
            # 顶层清单名 + 开括号；捕获开括号类型决定闭合符
            mt = re.match(r"^(STOCKS|WATCHLIST|W36)\s*=\s*(\[|\{)", l)
            if mt:
                out = [l]
                closer = "]" if mt.group(2) == "[" else "}"
                if l.split("#")[0].rstrip().endswith(closer):
                    blocks.append("\n".join(out))  # 单行块（如 WATCHLIST 推导式）已闭合
                    out = []
                    continue
                in_block = True
            continue
        out.append(l)
        # 闭合判据：去行尾注释后以闭合符结尾（兼容 `]  # 注释` 与 `...,)]`）
        if l.split("#")[0].rstrip().endswith(closer):
            in_block = False
            blocks.append("\n".join(out))
            out = []
    # 未闭合到文件尾 = 结构异常，丢弃该块（不误报）
    return blocks


def _extract_stocks_block(src: str) -> str:
    """兼容旧调用：返回第一个清单块文本（无块时返回 ""）。"""
    blocks = _extract_stocks_blocks(src)
    return blocks[0] if blocks else ""


def _block_has_hardcoded_codes(block: str) -> bool:
    """块内是否含硬编码 6 位代码（列表元组形式 `(code,` 或字典键形式 `'code':`）。"""
    if not block:
        return False
    code_lines = "\n".join(l.split("#")[0] for l in block.splitlines())
    return bool(re.search(r"\(\s*['\"]?\d{6}['\"]?\s*,", code_lines)
                or re.search(r"['\"]?\b\d{6}\b['\"]?\s*:", code_lines))


def _codes_in_block(block: str) -> set:
    """提取清单块内的 6 位代码集合（用于 E3 集合比对）。"""
    if not block:
        return set()
    code_lines = "\n".join(l.split("#")[0] for l in block.splitlines())
    return set(re.findall(r"(?<!\d)(\d{6})(?!\d)", code_lines))


def _selftest():
    """对抗性自测：4 样例全过才算门禁可用（--selftest，exit 0/1）。"""
    hard = (
        "STOCKS = [\n"
        "    (\"002318\",\"久立特材\"),\n"
        "    (\"300199\",\"翰宇药业\"),  # 注释里的票 (\"601865\",\"福莱特\") 不应触发\n"
        "]\n"
    )
    derived = "from analysis.fib_extension_scan import WATCHLIST\nSTOCKS = [(code, name) for code, name in WATCHLIST.items()]\n"
    tail_bracket = "STOCKS = [\n    (\"600030\",\"中信证券\"),\n]  # 旧式闭合\n"
    unclosed = "STOCKS = [\n    (\"600030\",\"中信证券\"),\n"
    cases = []
    b = _extract_stocks_block(hard)
    code_lines = "\n".join(l.split("#")[0] for l in b.splitlines())
    cases.append(("硬编码跨行检出", bool(re.search(r"\(\s*['\"]?\d{6}['\"]?\s*,", code_lines)), True))
    cases.append(("注释内票不误触发", "601865" not in code_lines, True))
    b2 = _extract_stocks_block(derived)
    cases.append(("单行推导式块可提取", bool(b2) and "WATCHLIST" in b2, True))
    cases.append(("推导式不误报", not re.search(r"\(\s*['\"]?\d{6}['\"]?\s*,", b2 or ""), True))
    b3 = _extract_stocks_block(tail_bracket)
    cases.append(("尾行带]闭合可检出", bool(re.search(r"\(\s*['\"]?\d{6}['\"]?\s*,", b3)), True))
    b4 = _extract_stocks_block(unclosed)
    cases.append(("未闭合返回空不误报", b4 == "", True))
    # 2026-12-18 新增：花括号字典块（W36 = { '600030': ... }）
    hard_dict = "W36 = {\n    '600030': 'sh.600030',\n    '300470': 'sz.300470',\n}\n"
    b5 = _extract_stocks_block(hard_dict)
    cases.append(("花括号字典块可提取", bool(b5) and "300470" in b5, True))
    cases.append(("花括号字典块硬编码可检出", _block_has_hardcoded_codes(b5), True))
    derived_dict = "from analysis.fib_extension_scan import WATCHLIST\nW36 = {c: _prefix(c) for c in WATCHLIST}\n"
    b6 = _extract_stocks_block(derived_dict)
    cases.append(("派生字典块不误报", not _block_has_hardcoded_codes(b6), True))
    # 集合相等检查（E3）：硬编码集合 != WATCHLIST 集合 => 违规
    cases.append(("集合不等被判违规", _codes_in_block(hard_dict) - {"600030", "300470"} == {"600030", "300470"} - {"600030", "300470"}, True))
    # 2026-12-18 新增（反向测试实证）：**多块**场景——文件内已有派生块 + 末尾追加硬编码块，
    # 只看首个块会漏检（原实现 exit 0 假绿）。必须遍历所有块。
    multi = ("from analysis.fib_extension_scan import WATCHLIST\n"
             "W36 = {c: _prefix(c) for c in WATCHLIST}\n"
             "W36 = {\n    '600030': 'sh.600030',\n    '300470': 'sz.300470',\n}\n")
    mblocks = _extract_stocks_blocks(multi)
    cases.append(("多块全量提取", len(mblocks) == 2, True))
    cases.append(("多块中末尾硬编码块被检出", any(_block_has_hardcoded_codes(b) for b in mblocks), True))
    cases.append(("多块中派生块不误报", sum(1 for b in mblocks if _block_has_hardcoded_codes(b)) == 1, True))
    ok = True
    for name, got, want in cases:
        mark = "✅" if got == want else "❌"
        if got != want:
            ok = False
        print(f"  {mark} {name}: got={got}")
    return 0 if ok else 1


def check_consumer_scripts():
    """E. 消费端脚本 STOCKS 不得硬编码 6 位代码元组（必须引用 WATCHLIST）.

    2026-10-16 adaptive_dual.STOCKS 硬编码 38 只 vs WATCHLIST 36 只漂移：
    多 3 只已移出关注池的票、缺 1 只新入池票（翰宇），盘前报告漏扫。
    规约：与 WATCHLIST 一致的清单必须 `from analysis.fib_extension_scan import WATCHLIST` 派生。
    """
    errs = []
    for rel in WATCHLIST_CONSUMER_SCRIPTS:
        p = os.path.join(WORKSPACE, rel)
        if not os.path.exists(p):
            errs.append(f"❌ [E] {rel} 不存在")
            continue
        with open(p, encoding="utf-8") as f:
            src = f.read()
        blocks = _extract_stocks_blocks(src)
        hard_blocks = [b for b in blocks if _block_has_hardcoded_codes(b)]
        if hard_blocks:
            errs.append(
                f"❌ [E] {rel} 清单仍含硬编码 6 位代码——违反 SSOT 规则，"
                f"应改为 `from analysis.fib_extension_scan import WATCHLIST` 派生"
                f"（命中 {len(hard_blocks)} 个块，源码行 {hard_blocks[0].splitlines()[0][:60] if hard_blocks else ''}）")
            continue
        # E2（2026-10-20 增）：派生证据——fib 直引 / 已派生模块转引 / 显式豁免注释，三选一
        evidence = (("from analysis.fib_extension_scan import WATCHLIST" in src)
                    or ("backtest_strategies import" in src)   # 裸模块名/带包名两种写法都算（转引）
                    or ("SSOT-EXEMPT:" in src))
        if not evidence:
            errs.append(f"❌ [E2] {rel} 无派生证据（需 fib_extension_scan.WATCHLIST 直引、"
                        f"backtest_strategies 转引或 SSOT-EXEMPT: 注释三选一）")
        continue
    return errs


def main():
    quiet = "--quiet" in sys.argv
    if "--selftest" in sys.argv:
        print("🧪 strategy_map_guard E 检查对抗自测")
        return _selftest()
    if not quiet:
        print("🚦 策略映射 / 关注池口径一致性门禁")
        print("=" * 60)

    try:
        watch = load_watchlist()
    except Exception as e:
        print(f"❌ 无法加载 WATCHLIST: {e}")
        return 1

    problems = []
    problems += check_map(watch)
    problems += check_summary(watch)
    problems += check_declared_count(
        WATCHLIST_MD, r"权威清单\s*(\d+)\s*只", watch, "C/memory/watchlist.md"
    )
    problems += check_declared_count(
        MEMORY_MD, r"Definitive\s*-\s*(\d+)\s*stocks", watch, "D/MEMORY.md"
    )
    problems += check_consumer_scripts()

    if problems:
        print(f"\n🚨 口径不一致 (WATCHLIST={len(watch)}只):")
        for p in problems:
            print(p)
        print("\n处置建议: 以 fib_extension_scan.WATCHLIST 为单一事实来源，"
              "用 analyze_all_stocks.py 重生成摘要、核对文档只数。")
        return 1

    if not quiet:
        print(f"✅ 口径一致: adaptive_strategy_map / analysis_summary_all.md / "
              f"watchlist.md / MEMORY.md 均 == WATCHLIST ({len(watch)}只)；"
              f"消费端脚本({len(WATCHLIST_CONSUMER_SCRIPTS)})无硬编码清单")
    return 0


if __name__ == "__main__":
    sys.exit(main())
