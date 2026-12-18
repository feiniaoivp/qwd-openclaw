#!/usr/bin/env python3
"""状态文件耐久性子进程门禁（state durability guard）

缘起（2026-10-21 深究第四轮）
----------------------------
TOOLS.md / MEMORY.md 早已写明铁律：「任何『重写型』数据脚本必须有写前 .bak 备份
+ 行数防倒退检查」。但 10-21 全仓扫描：60 个含 json.dump 的脚本里**提到 .bak 的 0 个**，
4 个 os.replace 原子写、0 个临时文件写法。铁律只有文档层（第 1 层），机器层（第 2 层）为空。
实证受害者：`data/runtime/portfolio_equity.csv` 自 2026-09-23 起 22 个交易日 total_value / 持仓数
全部冻结不变（整文件重写 + 读失败退化为空列表的组合，会让历史行在异常路径下静默归零）。

检查项（每条都对应真实铁律，不是泛泛规范）
------------------------------------------
C. **清空式重写高危**：同一函数内先 `open(X,"w")` 截断 X，之后才读取**同一个目标 X**
   的旧数据（读失败 → 空列表 → 写回只剩表头）。属"重写 + 退化路径"组合，直接可致数据全灭。
   （2026-10-22 第五轮升级：引入路径指纹判别——写目标与后读目标**可证明不同**的读不计入，
   消除「写产物 A 后读输入 B」类假阳性，从而具备接入流水线资格。）
W1. **重写型无备份**：函数内出现 `open(<命名文件>, "w")` 但全文件无 `.bak` 字样 → 告警。
W2. **CSV/JSON 无原子写**：整文件重写且无 `os.replace` / 临时文件 → 告警（只报 WARN，
    因为大量脚本是纯产出物，重跑即可重建；状态类是重点）。

路径指纹（第五轮）
------------------
`_resolve_shape()` 把路径表达式解析成可比较指纹：
  Constant 字符串 → ("const", v)；Name 变量 → 追踪函数内赋值表（深度 ≤3）；
  f-string → ("fstr", 首个字面段)；`open(X, ...)` 调用 → 直接取 X 的指纹；
  os.path.join(...) / 属性 / 下标 → 结构化组合。
比较时先 `_unwrap()` 剥掉 `.read_text()` 之类方法链包装；**任一方不可判定 → 保守视为同
目标（保留告警）**；双方均可判定且不等 → 判定为不同文件，不计入 C。

退出码：0 = 通过；1 = 命中 C（清空式重写高危）。
用法：
  python3 scripts/state_durability_guard.py            # 全扫 analysis/ + scripts/
  python3 scripts/state_durability_guard.py --selftest # 对抗性自测（含假阳性对抗样例）
"""
import argparse
import ast
import os
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 沙箱写点识别：共用 analysis.safe_write 的 SSOT 实现（2026-12-18）
# 一次性 tempfile 沙箱写入无需 .bak 备份（与 backup_guard 同口径）。
from analysis.safe_write import is_sandbox_path as _is_sandbox_path  # noqa: E402
from analysis.safe_write import sandbox_paths_in_tree as _sandbox_roots  # noqa: E402


def _is_named_write_open(node):
    """open(<非空第1参数>, "w"...)：针对具名路径文件（排除 stdout 之类）。"""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"):
        return False
    if not node.args:
        return False
    first = node.args[0]
    looks_path = isinstance(first, (ast.Name, ast.Attribute, ast.Subscript, ast.JoinedStr, ast.Call))
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        # 2026-12-18 修正：常量字符串路径也是具名路径（open('/prod/state.json', 'w')）。
        # 旧实现把 Constant 排除在白名单外 → 两参常量路径写点整类不被识别
        # → 同一函数内「写生产文件后读回同一文件」的高危模式可整类逃逸。
        # 仅排除显式的伪路径占位（'<' 开头，如 '<stdout>'）。
        looks_path = True
    if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value.startswith("<"):
        return False
    modes = list(node.args[1:]) + [k.value for k in node.keywords if k.arg == "mode"]
    for m in modes:
        if isinstance(m, ast.Constant) and isinstance(m.value, str) and m.value.startswith("w"):
            return looks_path
    return False


def _call_name(node):
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            return node.func.attr
    return ""


def _flock_lock_write_targets(fn):
    """找出「文件锁」形态的 open(...,'w')：打开结果被传给 fcntl.flock。

    背景（2026-12-18）：analysis/bs_session.py 的 baostock 批量拉取锁是
    flock 锁文件，文件内容仅为 pid、每次持锁都被截断重写 → **备份语义不适用**
    （备份会为每次抢锁积累一个 .bak 垃圾文件，且锁文件损坏不影响正确性）。
    这种形态不计入 W1「重写型无 .bak 备份」告警。

    识别方式为 AST 数据流（不是文件名匹配、不是塞关键字）：
        f = open(LOCK_PATH, 'w')
        fcntl.flock(f, ...)      # 或 _fcntl.flock(f, ...)
    → 返回 {该 open 的行号集合}
    """
    locked_lines = set()
    # 收集被 flock 使用的变量名
    flock_vars = set()
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        fn_name = _call_name(node)
        if fn_name != "flock":
            continue
        for arg in node.args[:1]:
            if isinstance(arg, ast.Name):
                flock_vars.add(arg.id)
    if not flock_vars:
        return locked_lines
    # 找出 open 结果赋值给这些变量的写点
    for node in ast.walk(fn):
        if not isinstance(node, ast.Assign):
            continue
        if not isinstance(node.value, ast.Call):
            continue
        if not _is_named_write_open(node.value):
            continue
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id in flock_vars:
                locked_lines.add(node.value.lineno)
    return locked_lines


def _atomic_replace_targets(fn, varmap):
    """找出「先写临时文件、随后 os.replace 到目标」的原子写形态。

    返回：set of 临时路径指纹（写入这些路径的写点不算「直接重写目标」）。

    识别（AST 数据流，非文本匹配）：
      tmp = path + '.tmp'          # 临时变量赋值为目标 + 后缀
      with open(tmp, 'w') as f: ... # 写临时文件
      os.replace(tmp, path)        # 原子替换到目标

    这种形态是**最佳实践**（崩溃不留半截文件，旧数据在 replace 前一直有效），
    因此不计入 W1「重写型无 .bak 备份」告警——否则 local_store.py / cache.py
    这类已用 tmp+os.replace 的文件会被误报。

    ⚠️ varmap 必须用**函数内**作用域：全树 varmap 会被同名变量跨函数污染
    （local_store.py 的 _save_meta 与 _save_daily 都用 tmp_path，
     全树取后者 → 前者的临时路径指纹丢失 → 误报）。
    """
    tmp_shapes = set()
    for node in ast.walk(fn):
        if not (isinstance(node, ast.Call) and _call_name(node) == "replace"):
            continue
        if len(node.args) < 2:
            continue
        src_shape = _resolve_shape(node.args[0], varmap)
        if src_shape is not None:
            tmp_shapes.add(src_shape)
    return tmp_shapes


# ---------------- 路径指纹（2026-10-22 第五轮） ----------------

def _resolve_shape(expr, varmap, depth=0):
    """把路径表达式解析成可比较指纹；None = 不可判定。"""
    if depth > 3 or expr is None:
        return None
    if isinstance(expr, ast.Constant):
        if isinstance(expr.value, str):
            return ("const", expr.value)
        return None
    if isinstance(expr, ast.Name):
        if expr.id in varmap:
            return _resolve_shape(varmap[expr.id], varmap, depth + 1)
        return ("name", expr.id)
    if isinstance(expr, ast.Attribute):
        # 2026-12-18 修正：属性名必须保留。旧实现返回 ("attr", <owner>)，
        # 随后 _unwrap 剥掉 attr → pc.STATE_FILE 与 pc.TRADES_FILE 双双退化成
        # ("name","pc") → 被判成「同一目标」→ force_stop_shadow_drill.py 假阳性。
        # 正确指纹：("attr", <owner>, <attrname>)。
        return ("attr", _resolve_shape(expr.value, varmap, depth + 1), expr.attr)
    if isinstance(expr, ast.Subscript):
        return ("sub", _resolve_shape(expr.value, varmap, depth + 1))
    if isinstance(expr, ast.JoinedStr):
        parts = [v.value for v in expr.values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
        return ("fstr", parts[0] if parts else "")
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        # 2026-12-18 新增：字符串拼接（tmp_path = path + '.tmp'）也要可判定，
        # 否则 tmp+os.replace 的原子写形态无法被识别 → local_store.py 被误报。
        return ("concat", _resolve_shape(expr.left, varmap, depth + 1),
                _resolve_shape(expr.right, varmap, depth + 1))
    if isinstance(expr, ast.Call):
        fname = _call_name(expr)
        if fname == "open" and expr.args:
            # open(X, 'r') 的路径就是 X
            return _resolve_shape(expr.args[0], varmap, depth + 1)
        args = tuple(_resolve_shape(x, varmap, depth + 1) for x in expr.args)
        return ("call", fname, args)
    return None


def _unwrap(shape):
    """剥掉方法链/下标包装：open(p).read_text() → p 的指纹。

    ⚠️ 2026-12-18：`attr` **不可**无条件剥掉属性名。
    旧实现把 ("attr", X) 剥成 X，导致 pc.STATE_FILE 与 pc.TRADES_FILE 指纹相同
    （都退化成 ("name","pc")）→ 假阳性告警。
    现在 attr 保留完整三元组，只剥 sub（下标）；方法链 open(p).read_text()
    走的是 call 形状，本就不依赖 attr 分支。
    """
    while isinstance(shape, tuple) and shape and shape[0] in ("sub",) and len(shape) >= 2:
        shape = shape[1]
    return shape


def _same_path(a, b):
    """两个路径指纹是否指向同一目标。任一方不可判定 → 保守 True（保留告警）。"""
    a, b = _unwrap(a), _unwrap(b)
    if a is None or b is None:
        return True
    return a == b


def _build_varmap(fn):
    """函数内 Name → 赋值右值（按行序取最后一次），供路径指纹回溯。"""
    varmap = {}
    nodes = sorted([n for n in ast.walk(fn) if hasattr(n, "lineno")], key=lambda n: n.lineno)
    for n in nodes:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            varmap[n.targets[0].id] = n.value
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
            varmap[n.target.id] = n.value
    return varmap


_READ_FUNCS = {"DictReader", "load", "read_csv", "read_text", "loads"}


def _read_target_expr(n):
    """提取读调用的路径表达式；方法链形式 open(X).read_text() 取 open 的第一参。"""
    if _call_name(n) not in _READ_FUNCS:
        return None
    if n.args:
        return n.args[0]
    if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Call) and n.func.value.args:
        return n.func.value.args[0]
    return None


def scan_file(path):
    """返回 (critical, warns) 列表，元素形如 (line, msg)。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
    except (OSError, UnicodeDecodeError):
        return [], []
    try:
        tree = ast.parse(src, filename=path)
    except SyntaxError:
        return [], []
    has_bak = ".bak" in src
    has_atomic = "os.replace" in src or "NamedTemporaryFile" in src or "mkstemp" in src
    sandbox_names = _sandbox_roots(tree)
    crit, warns = [], []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        body_nodes = sorted(
            [n for n in ast.walk(fn) if hasattr(n, "lineno")], key=lambda n: n.lineno
        )
        write_calls = [n for n in body_nodes if _is_named_write_open(n)]
        # 结构化沙箱豁免（2026-12-18）：路径派生自 tempfile 沙箱 → 一次性写入，
        # 无需 .bak 备份、不计入 C/W1（与 backup_guard 同口径，SSOT 在 analysis.safe_write）。
        write_calls = [w for w in write_calls
                       if not _is_sandbox_path(w.args[0], sandbox_names)]
        if not write_calls:
            continue
        varmap = _build_varmap(fn)
        # 原子替换写点豁免（2026-12-18）：tmp + os.replace(tmp, target) 是最佳实践，
        # 不算「直接重写目标」→ 不报 W1。但它仍计入 C 的写-读顺序检查（写的是 tmp，
        # 读的是 target → 指纹不同 → 天然不匹配）。
        tmp_shapes = _atomic_replace_targets(fn, varmap)
        # 文件锁豁免（2026-12-18）：flock 锁文件内容仅 pid、每次持锁重写 →
        # 备份语义不适用（备份会为每次抢锁积累 .bak 垃圾），不计入 W1。
        flock_lines = _flock_lock_write_targets(fn)
        direct_writes = [w for w in write_calls
                         if _resolve_shape(w.args[0], varmap) not in tmp_shapes
                         and w.lineno not in flock_lines]
        # 收集读调用：行号 + 路径指纹
        read_calls = []
        for n in body_nodes:
            tgt = _read_target_expr(n)
            if tgt is not None:
                read_calls.append((n.lineno, _resolve_shape(tgt, varmap)))
        for w in write_calls:
            w_line = w.lineno
            w_shape = _resolve_shape(w.args[0], varmap)
            # C: 写之后才读「同一目标」的旧数据
            reads_after = [ln for ln, rshape in read_calls if ln > w_line and _same_path(rshape, w_shape)]
            assigns_empty = any(
                isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id in ("existing_rows", "rows", "merged") for t in n.targets)
                and isinstance(n.value, ast.List)
                and n.lineno > w_line
                for n in body_nodes
            )
            if reads_after and (assigns_empty or len(reads_after) >= 2):
                crit.append((
                    w_line,
                    f"{fn.name}(): open(...,'w') 在行 {w_line} 已截断，但行 {reads_after[0]} 才读同一目标的旧数据"
                    f"{'（且失败分支赋空列表）' if assigns_empty else '（读与写顺序颠倒）'} → 清空式重写风险",
                ))
        # W1/W2（沿用第四轮口径，但只用 direct_writes：tmp+os.replace 的临时写点不算）
        if not has_bak and direct_writes:
            warns.append((direct_writes[0].lineno, f"{fn.name}(): 重写型写文件但全文件无 .bak 备份"))
        if not has_atomic and path.endswith(("portfolio_core.py",)):
            warns.append((write_calls[0].lineno, f"{fn.name}(): 关键状态文件整文件重写且非原子（无 os.replace）"))
    return crit, warns


def iter_py(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d
            for d in dirnames
            if d not in {".git", "__pycache__", "backups", "venv", ".venv", "node_modules", "data_cache"}
        ]
        for fn in filenames:
            if fn.endswith(".py"):
                yield os.path.join(dirpath, fn)


def selftest():
    bad = [
        # bad0: 写在前、读同一 const 路径在后 + 空列表回退 = 清空式重写
        "import csv\ndef f(p):\n"
        "    with open(p, 'w') as g:\n        g.write('x')\n"
        "    try:\n        rows = list(csv.DictReader(open(p)))\n"
        "    except Exception:\n        rows = []\n    return rows\n",
        # bad1: 写目标与读目标是不同变量但赋值指向同一路径（varmap 必须穿透）
        "import json\ndef f():\n"
        "    out = 'state.json'\n    with open(out, 'w') as g:\n        g.write('x')\n"
        "    inp = 'state.json'\n    try:\n        rows = json.load(open(inp))\n    except Exception:\n        rows = []\n    return rows\n",
        # bad2: 读经方法链 open(p).read_text()，_unwrap 必须还原同目标
        "def f(p):\n"
        "    with open(p, 'w') as g:\n        g.write('x')\n"
        "    try:\n        s = open(p).read_text()\n        s2 = open(p).read_text()\n    except Exception:\n        s = ''\n    return s\n",
        # bad3: 【2026-12-18 新增】写 pc.STATE_FILE 后读 pc.STATE_FILE（同一属性）→ 必须命中
        #        （旧实现因 attr 解包丢属性名，bad3 与 good4 不可区分 → 双重漏报+假阳性）
        "import json\ndef f():\n"
        "    with open(pc.STATE_FILE, 'w') as g:\n        json.dump({}, g)\n"
        "    try:\n        st = json.load(open(pc.STATE_FILE))\n"
        "        st2 = json.load(open(pc.STATE_FILE))\n"
        "    except Exception:\n        st = {}\n"
        "    rows = json.load(open(pc.STADE_FILE))\n    return rows\n",
        # bad4: 【2026-12-18 新增】沙箱豁免不得过度：同文件内写生产路径 →
        #        沙箱写放过，但生产写仍须命中 C（写在前、读同目标在后）。
        "import json, os, tempfile\ndef f():\n"
        "    tmp = tempfile.mkdtemp(prefix='x_')\n"
        "    with open(os.path.join(tmp, 'scratch.json'), 'w') as g:\n        json.dump({}, g)\n"
        "    with open('/prod/state.json', 'w') as g:\n        json.dump({}, g)\n"
        "    try:\n        st = json.load(open('/prod/state.json'))\n"
        "        st2 = json.load(open('/prod/state.json'))\n"
        "    except Exception:\n        st = {}\n"
        "    rows = json.load(open('/prod/state.json'))\n    return rows\n",
        # bad5: 【2026-12-18 新增】原子替换豁免不得过度：直接写目标（不经 tmp）
        #        → 写在前、读同目标在后，必须命中 C。
        "import json\ndef f():\n"
        "    with open('/prod/state.json', 'w') as g:\n        json.dump({}, g)\n"
        "    try:\n        st = json.load(open('/prod/state.json'))\n"
        "        st2 = json.load(open('/prod/state.json'))\n"
        "    except Exception:\n        st = {}\n"
        "    rows = json.load(open('/prod/state.json'))\n    return rows\n",
    ]
    good = [
        # good0: 先读后写（正确顺序）
        "import csv\ndef f(p):\n"
        "    rows = list(csv.DictReader(open(p)))\n"
        "    open(p, 'w').write('x')\n    return rows\n",
        # good1: 只写不读
        "def f(p):\n    with open(p, 'w') as g:\n        g.write('x')\n",
        # good2: 【假阳性对抗】写当日产物 A，之后读输入 B —— 可证明不同目标，必须放过
        #        （2026-10-21 实扫误报：validate_strategies.py 写 validation_{today}.json 后读
        #         adaptive_params.json；adaptive_dual.py 写 arbitration_{today}.json 后读
        #         portfolio_sim_state.json）
        "import json, os\ndef f(WS, today):\n"
        "    outfile = os.path.join(WS, 'analysis', f'validation_{today}.json')\n"
        "    with open(outfile, 'w', encoding='utf-8') as fh:\n        json.dump({}, fh)\n"
        "    params_file = os.path.join(WS, 'data', 'adaptive_params.json')\n"
        "    if os.path.exists(params_file):\n"
        "        try:\n            with open(params_file, 'r', encoding='utf-8') as fh:\n                data = json.load(fh)\n"
        "        except Exception:\n            data = {}\n    return data\n",
        # good3: 【假阳性对抗】写 var A、读 var B，两变量指向不同 const 路径
        "import json\ndef f():\n"
        "    outp = 'result.json'\n    with open(outp, 'w') as g:\n        json.dump({}, g)\n"
        "    inp = 'input_params.json'\n"
        "    try:\n        rows = json.load(open(inp))\n    except Exception:\n        rows = []\n    return rows\n",
        # good4: 【2026-12-18 新增·核心回归】同模块不同属性 → 必须放过
        #        实扫假阳性：force_stop_shadow_drill.py 写 pc.STATE_FILE 后读 pc.TRADES_FILE
        #        （不同文件），旧实现把两者 attr 解包成 ("name","pc") → 误判同目标 → HIGH 假阳性。
        "import json\ndef f():\n"
        "    with open(pc.STATE_FILE, 'w') as g:\n        json.dump({}, g)\n"
        "    led = [t for t in json.load(open(pc.TRADES_FILE)) if t.get('symbol') in arm]\n"
        "    led2 = [t for t in json.load(open(pc.TRADES_FILE))]\n"
        "    return led + led2\n",
        # good5: 【2026-12-18 新增】一次性 tempfile 沙箱内写 → 放过（不需 .bak 备份）
        #        判据为 AST 数据流（tempfile.mkdtemp 派生），非文件名匹配。
        "import os, tempfile\ndef f():\n"
        "    tmp = tempfile.mkdtemp(prefix='x_')\n"
        "    p = os.path.join(tmp, 'ledger.jsonl')\n"
        "    with open(p, 'w', encoding='utf-8') as fh:\n        fh.write('a')\n"
        "    return p\n",
        # good6: 【2026-12-18 新增】TemporaryDirectory with-as 沙箱 + 别名派生 → 放过
        "import os, tempfile\ndef f():\n"
        "    with tempfile.TemporaryDirectory() as tmp:\n"
        "        p = os.path.join(tmp, 'x.json')\n"
        "        with open(p, 'w') as fh:\n            fh.write('a')\n"
        "    return p\n",
        # good7: 【2026-12-18 新增】tmp + os.replace(tmp, target) 原子写 → 放过 W1
        #        （最佳实践：不留半截文件，旧数据在 replace 前一直有效）
        "import json, os\ndef f(path):\n"
        "    tmp_path = path + '.tmp'\n"
        "    with open(tmp_path, 'w') as g:\n        json.dump({}, g)\n"
        "    os.replace(tmp_path, path)\n"
        "    return path\n",
    ]
    # W1 维度样例：重写型无 .bak 备份 → 应告警（WARN）
    warn_bad = [
        # wbad0: 普通重写型写 → 必须告警 W1
        "def f(p):\n    with open(p, 'w') as g:\n        g.write('x')\n",
        # wbad1: 【2026-12-18 新增】文件锁豁免不得过度：变量名叫 lock 但**未** flock
        #        → 仍是普通重写 → 必须告警 W1
        "def f(p):\n    lock = open(p, 'w')\n    lock.write('x')\n    lock.close()\n",
    ]
    warn_good = [
        # wgood0: 【2026-12-18 新增】flock 锁文件 → 备份语义不适用 → 放过 W1
        "import fcntl\ndef f(p):\n    f = open(p, 'w')\n    fcntl.flock(f, fcntl.LOCK_EX)\n"
        "    f.write('123')\n    f.close()\n",
        # wgood1: 【2026-12-18 新增】模块别名 _fcntl.flock → 同样放过
        "import fcntl as _fcntl\ndef f(p):\n    f = open(p, 'w')\n"
        "    _fcntl.flock(f, _fcntl.LOCK_EX)\n    f.write('123')\n    f.close()\n",
    ]
    fails = []
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        for i, s in enumerate(bad):
            fp = os.path.join(td, f"bad{i}.py")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(s)
            c, _ = scan_file(fp)
            if not c:
                fails.append(f"漏报 bad#{i}")
        for i, s in enumerate(good):
            fp = os.path.join(td, f"good{i}.py")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(s)
            c, _ = scan_file(fp)
            if c:
                fails.append(f"误报 good#{i}: {c}")
        # W1 维度
        for i, s in enumerate(warn_bad):
            fp = os.path.join(td, f"wbad{i}.py")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(s)
            _, w = scan_file(fp)
            if not w:
                fails.append(f"漏报 wbad#{i}（W1 未告警）")
        for i, s in enumerate(warn_good):
            fp = os.path.join(td, f"wgood{i}.py")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(s)
            _, w = scan_file(fp)
            if w:
                fails.append(f"误报 wgood#{i}（W1 误告警）: {w}")
    if fails:
        print("❌ selftest 失败：")
        for x in fails:
            print("  " + x)
        return 1
    print(f"✅ selftest 通过：高危 {len(bad)}/{len(bad)} 命中、合法 {len(good)}/{len(good)} 放过"
          f"（含 2 例假阳性对抗 + {len(good) - 5} 例豁免样例）、"
          f"W1 维度 {len(warn_bad)}/{len(warn_bad)} 命中 + {len(warn_good)}/{len(warn_good)} 放过")
    return 0


def main():
    ap = argparse.ArgumentParser(description="状态文件耐久性门禁（重写/备份/原子写）")
    ap.add_argument("--root", default=None)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--max-warn", type=int, default=0,
                    help="WARN 打印上限（0=不限，默认不限）")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    roots = [a.root] if a.root else [os.path.join(WORKSPACE, "analysis"), os.path.join(WORKSPACE, "scripts")]
    files = []
    for r in roots:
        files.extend(iter_py(r))
    crit, warn = [], []
    for f in files:
        c, w = scan_file(f)
        rel = os.path.relpath(f, WORKSPACE)
        crit.extend((rel, ln, m) for ln, m in c)
        warn.extend((rel, ln, m) for ln, m in w)
    print(f"扫描 {len(files)} 个脚本")
    print(f"🔴 HIGH（清空式重写·同目标先写后读）: {len(crit)}")
    for p, ln, m in crit[:10]:
        print(f"  {p}:{ln}  {m}")
    print(f"🟡 WARN（重写无备份/非原子）: {len(warn)}")
    # 2026-12-18 修正：原先只打印前 6 条 → 32 处告警只露 6 条，
    # 无法定位全量违点（可观测性缺陷）。改为默认打印全部，
    # 上限用 --max-warn 控制（0 = 不限）。
    limit = a.max_warn if a.max_warn and a.max_warn > 0 else len(warn)
    for p, ln, m in warn[:limit]:
        print(f"  {p}:{ln}  {m}")
    if limit < len(warn):
        print(f"  …（另有 {len(warn) - limit} 条，用 --max-warn 0 查看全部）")
    if crit:
        print("\n❌ 门禁失败（exit 1）：重写型脚本必须先读后写，失败分支不得以空列表继续写")
        return 1
    print("\n✅ 门禁通过（exit 0）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
