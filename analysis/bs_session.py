#!/usr/bin/env python3
"""
Baostock 单例会话管理器
=======================
全进程复用同一个 baostock 登录会话，避免连接池耗尽 ([Errno 9] Bad file descriptor)。
所有需要 baostock 的脚本统一 import 此模块。
"""


# ── sys.path 样板（TOOLS.md 强制；2026-09-19）──
# 脚本模式下 sys.path[0] 是脚本所在目录而非工作区根，
# 必须显式插入工作区根（供 `from analysis.xxx`）+ analysis/（供子包引用）。
import os as _os, sys as _sys
_WORKSPACE = _os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (_WORKSPACE, _os.path.join(_WORKSPACE, "analysis")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

import atexit
import baostock as bs
import threading
import time
import logging
import json
import os
from datetime import datetime

# 网络兜底：baostock 内部 socket 多数不传 timeout，默认永久等待
# （2026-09-16 事故：拉取时阻塞在 sock_recv 导致进程永久挂起）
from analysis.net_guard import install_default_timeout, network_timeout_guard

install_default_timeout()

# ── 函数体内超时护栏常量（err.dist-io-no-timeout 铁律①：入口装 net_guard ≠ 全链路免疫）──
_LOGIN_TIMEOUT = 15.0   # 登录握手（内部会新建 socket，guard 保证其继承超时）；10-02 事故失败登录要 ~60s，15s 硬顶可缩短负缓存周期
_QUERY_TIMEOUT = 30.0   # 单次查询请求响应（新 socket 路径的兜底；常驻连接另有 _harden_socket 钉住）
_SOCKET_TIMEOUT = float(_os.getenv("NET_TIMEOUT_SEC", "20"))  # 常驻连接 recv 上限，与 net_guard 默认一致


def _harden_socket() -> None:
    """
    给 baostock 常驻连接（baostock.common.context.default_socket）显式钉住超时。

    为什么必须（09-30 提出、10-19 随 err.dist-io-no-timeout 提升的遗留缺口）：
      socket.setdefaulttimeout() 只影响**之后新建**的 socket；baostock 的
      SocketUtil.connect() 不调 settimeout，常驻连接的超时在创建那一刻被冻结。
      全部查询 I/O 都走这一条连接（sock.send_msg → context.default_socket），
      若它建立早于护栏安装（外部直接 bs.login() 的旧路径 / 外部库把 default
      改回 None 后 TTL 重登），recv 会永久挂起（09-16 / 09-29 事故形态）。
      本函数在登录成功后与每次查询前自愈，且**不放宽**已有更严的超时。
    """
    try:
        import baostock.common.context as _bs_ctx
        sock_obj = getattr(_bs_ctx, "default_socket", None)
        if sock_obj is None:
            return
        cur = sock_obj.gettimeout()
        if cur is None or cur > _SOCKET_TIMEOUT:
            sock_obj.settimeout(_SOCKET_TIMEOUT)
            if cur is None:
                log.warning(f"[BS] 常驻连接原超时=None（挂死风险），已修正为 {_SOCKET_TIMEOUT}s")
            else:
                log.info(f"[BS] 常驻连接超时 {cur}s → {_SOCKET_TIMEOUT}s")
    except Exception as e:
        log.warning(f"[BS] 常驻连接加固失败（不阻断）: {e}")

log = logging.getLogger(__name__)

# ══ baostock EOF 死循环守卫（2026-12-04 定性，RC≥3 家族收口）══════════════
# 根因：baostock/util/socketutil.py::send_msg 的 `while True: recv()` 循环
# **没有 EOF 判断**——服务端 accept 后立即 close（EOF）时 recv() 秒回 b''，
# 循环以 CPU 全速空转且**永不阻塞** → socket 超时（net_guard / 常驻钉住）
# 永远不触发。实证：2026-12-03 哨兵挂死（/tmp probe 日志 67MB 全是 b'' 累积）、
# 2026-12-04 cron_health_check 数据源健康检查被 600s 外层超时连坐（pid 13174）。
# 修复：包装 SocketUtil.connect（单例），给每条 baostock 连接换上 EOF 感知代理——
# recv() 返回 b''（EOF）时改返回协议分隔符 _EOF_SENTINEL，send_msg 的循环按
# 「读到消息边界」自然退出；残缺报文走 baostock 既有解析错误路径（"网络接收错误"），
# 登录/查询**快速失败**而非挂死。覆盖面：全部 baostock 模块均以 `sock.send_msg(...)
# 动态属性调用（源码 grep 坐实 40+ 调用点），patch 单例 connect 即全链路生效。
_EOF_SENTINEL = b"<![CDATA[]]>\n"  # 协议消息分隔符（send_msg 循环的退出判据）
_bs_socket_patch_installed = False

# 物理口旁路缓存
_bs_bind_ip_cache = {"ip": None, "ts": 0.0}
_bs_real_ip_cache = {"ip": None, "ts": 0.0}
_BYPASS_REAL_IP_TTL = 3600  # DoH 解析缓存 1h


class _EofGuardSocket:
    """socket 代理：EOF（recv 返回 b''）时返回分隔符，杜绝上层 while True 空转。
    其余属性全部委托内层真实 socket（send/settimeout/close/...，_harden_socket
    对 wrapper 调 gettimeout/settimeout 也经 __getattr__ 透传）。"""

    def __init__(self, inner):
        self._inner = inner

    def recv(self, bufsize: int):
        data = self._inner.recv(bufsize)
        if data == b"":
            # EOF：服务端已关闭连接。返回分隔符让 send_msg 循环立即退出，
            # 残缺报文由 baostock 既有解析路径报错（快速失败，不挂死不空转）。
            return _EOF_SENTINEL
        return data

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def __enter__(self):
        self._inner.__enter__()
        return self

    def __exit__(self, *exc):
        return self._inner.__exit__(*exc)


# ══ 物理口旁路（2026-12-04 深究定性，连接创建点修复）══════════════
# 根因：baostock 服务端(114.94.20.42:10030)拒绝代理出口 IP——TUN 路径 TCP 能建连
# 但登录报文即被掐（connect 5s + 服务端立即 EOF → 客户端报「网络接收错误/
# 接收数据异常」）；家宽物理口(en0)出站正常（connect 1s、服务端正常等待请求、
# 完整 bs.login() 0.2s 成功）。本机 Clash 仅 11 条规则且尾规则 Match->GLOBAL
# 全量走代理、无 baostock 直连条目 → 12-03 21:28 节点/路由形态变化后 baostock
# 连续失败 51 次/20h（sentry 实锤）。
# 方案：在 SocketUtil.connect 包装层做旁路——
#   1) DoH 解析真实 IP（本机系统 DNS 被 fake-ip 污染，直接解析只会拿到 198.18.x.x）；
#   2) socket bind 物理口 IP（ipconfig getifaddr en0），强制出站走家宽；
#   3) 创建即 settimeout（铁律③：超时在创建那一刻冻结）；
#   4) 包 EOF 感知代理（继承 12-04 上午 EOF 死循环守卫语义）。
# 回退链：旁路连接失败 → 原生路径（域名/TUN）+ EOF 包裹，不比现状差；
# 杀接开关：BAOSTOCK_PHYS_BYPASS=0 完全关闭旁路；BAOSTOCK_BIND_IP/BAOSTOCK_REAL_IP 可手动钉死。

def _get_physical_bind_ip() -> str | None:
    """探测物理口 IP（macOS: ipconfig getifaddr en0；env BAOSTOCK_BIND_IP 优先）。失败返回 None=不旁路。"""
    env_ip = _os.getenv("BAOSTOCK_BIND_IP")
    if env_ip:
        return env_ip
    c = _bs_bind_ip_cache
    if c["ip"] and time.time() - c["ts"] < 600:
        return c["ip"]
    try:
        import subprocess as _sp
        r = _sp.run(["ipconfig", "getifaddr", "en0"], capture_output=True, text=True, timeout=5)
        ip = (r.stdout or "").strip()
        if ip:
            c.update(ip=ip, ts=time.time())
            return ip
    except Exception:
        pass
    return None


def _resolve_baostock_real_ip() -> str:
    """DoH 解析 baostock 真实 IP（系统 DNS 被 fake-ip 污染不可用）。失败回退原域名（现状路径）。"""
    env_ip = _os.getenv("BAOSTOCK_REAL_IP")
    if env_ip:
        return env_ip
    c = _bs_real_ip_cache
    if c["ip"] and time.time() - c["ts"] < _BYPASS_REAL_IP_TTL:
        return c["ip"]
    import urllib.request as _ur, json as _json
    for doh in ("https://dns.alidns.com/resolve?name=public-api.baostock.com&type=A",
                "https://cloudflare-dns.com/dns-query?name=public-api.baostock.com&type=A"):
        try:
            req = _ur.Request(doh, headers={"accept": "application/dns-json"})
            d = _json.loads(_ur.urlopen(req, timeout=5).read())
            ips = [a["data"] for a in d.get("Answer", []) if a.get("type") == 1]
            if ips:
                c.update(ip=ips[0], ts=time.time())
                return ips[0]
        except Exception:
            continue
    return "public-api.baostock.com"


def _install_baostock_socket_patch() -> None:
    """包装 baostock 单例 SocketUtil.connect：物理口旁路 + EOF 守卫（幂等；失败仅告警不阻断）。"""
    global _bs_socket_patch_installed
    if _bs_socket_patch_installed:
        return
    try:
        import socket as _socket
        import baostock.util.socketutil as _bs_sockutil
        import baostock.common.context as _bs_ctx
        import baostock.common.contants as _ct
        _orig_connect = _bs_sockutil.SocketUtil.connect
        bypass_enabled = _os.getenv("BAOSTOCK_PHYS_BYPASS", "1") != "0"

        def _wrap_eof(raw):
            if raw is not None and not isinstance(raw, _EofGuardSocket):
                return _EofGuardSocket(raw)
            return raw

        def _patched_connect(sock_util_self):
            if not bypass_enabled:
                _orig_connect(sock_util_self)
                setattr(_bs_ctx, "default_socket", _wrap_eof(getattr(_bs_ctx, "default_socket", None)))
                return
            bind_ip = _get_physical_bind_ip()
            target_ip = _resolve_baostock_real_ip() if bind_ip else _ct.BAOSTOCK_SERVER_IP
            s = None
            try:
                s = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
                if bind_ip:
                    s.bind((bind_ip, 0))
                s.settimeout(_SOCKET_TIMEOUT)  # 铁律③：超时在创建那一刻被冻结，必须创建即钉
                t0 = time.time()
                s.connect((target_ip, _ct.BAOSTOCK_SERVER_PORT))
                setattr(_bs_ctx, "default_socket", _wrap_eof(s))
                log.info(f"[BS] 连接成功: {target_ip}:{_ct.BAOSTOCK_SERVER_PORT} bind={bind_ip or 'default'} ({time.time()-t0:.2f}s)")
            except Exception as e:
                try:
                    if s is not None:
                        s.close()
                except Exception:
                    pass
                # 旁路失败回退原生路径（域名/TUN）+ EOF 包裹，保证不比现状差
                log.warning(f"[BS] 物理口旁路连接失败({e})，回退原生路径")
                _orig_connect(sock_util_self)
                setattr(_bs_ctx, "default_socket", _wrap_eof(getattr(_bs_ctx, "default_socket", None)))

        _bs_sockutil.SocketUtil.connect = _patched_connect
        _bs_socket_patch_installed = True
        log.info("[BS] socket patch 已安装（物理口旁路 + EOF 死循环守卫，SocketUtil.connect 包装）")
    except Exception as e:
        log.warning(f"[BS] socket patch 安装失败（降级为仅超时护栏）: {e}")


_install_baostock_socket_patch()

_bs_lock = threading.RLock()  # 2026-11-04 T2-3: Lock→RLock，支持查询全程持锁（内嵌 ensure_login 不死锁）

# ── 跨进程批量拉取互斥（2026-12-12 新增，深究结论）──
# baostock 单账号/出口只允许一个活跃会话：后登录者会踢掉先登录者的会话。
# _bs_lock 只是线程锁，**只串行同进程内线程**；两个独立进程（如 csv 补拉 +
# refresh-liq 并行）各自 login 会互相踢线 → 对方批量查询集体报「用户未登录」
# （livelock：A 踢 B → B force_relogin 又踢 A → …）。
# 解法：fcntl.flock 跨进程排他锁。**批量拉取入口必须先抢到此锁**，抢不到说明
# 另一进程正占着 baostock 会话 → 快速失败（不重试/不排队），避免踢线死循环。
import fcntl as _fcntl
from contextlib import contextmanager
from analysis.safe_write import backup_atomic_write
_BAOSTOCK_BATCH_LOCK_PATH = os.path.join(_WORKSPACE, "data", "runtime", "baostock_batch.lock")


@contextmanager
def baostock_batch_lock(block: bool = False, wait_seconds: float = 1.0):
    """跨进程批量拉取排他锁。

    用法（批量拉取脚本主循环前）：
        with baostock_batch_lock():  # 抢不到立刻抛 BlockingIOError，由脚本快速失败
            <整个批量拉取体>

    block=False（默认）：非阻塞抢锁，抢不到抛 BlockingIOError —— 批量脚本应捕获并
    打可见告警后退出（exit 非 0），不要重试，防两个进程互相踢线。
    block=True：阻塞等待，仅用于确认可串行的短场景。
    """
    os.makedirs(os.path.dirname(_BAOSTOCK_BATCH_LOCK_PATH), exist_ok=True)
    f = open(_BAOSTOCK_BATCH_LOCK_PATH, "w")
    try:
        flags = _fcntl.LOCK_EX | (_fcntl.LOCK_NB if not block else 0)
        if block:
            # 带超时的阻塞抢锁（flock 本身无超时，轮询退化）
            deadline = time.time() + wait_seconds
            while True:
                try:
                    _fcntl.flock(f, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
                    break
                except (BlockingIOError, OSError):
                    if time.time() >= deadline:
                        raise BlockingIOError(
                            f"baostock 批量拉取锁被其他进程占用（>{wait_seconds}s），{_BAOSTOCK_BATCH_LOCK_PATH}")
                    time.sleep(0.1)
        else:
            try:
                _fcntl.flock(f, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
            except (BlockingIOError, OSError):
                raise BlockingIOError(
                    f"baostock 批量拉取锁被其他进程占用（{_BAOSTOCK_BATCH_LOCK_PATH}）。"
                    "baostock 单会话/账号，禁止两个拉取进程并行（会互相踢线）。")
        f.write(str(os.getpid()))
        f.flush()
        yield
    finally:
        try:
            _fcntl.flock(f, _fcntl.LOCK_UN)
        except Exception:
            pass
        f.close()
_bs_logged_in = False
_bs_logged_out = False  # 2026-12-18：登出幂等标记（防 atexit 二次登出触发 fd 错误）
_last_login_time = 0.0
_LAST_LOGIN_FAIL_TIME = 0.0
_LOGIN_FAIL_COOLDOWN = 300  # 登录失败后 5 分钟内不再重试（2026-10-02：baostock 服务端不可用时每次失败登录要 ~60s，无负缓存会把整个回测拖死）
# IP 黑名单长退避（2026-12-09）：10001011 = 服务端按 IP 封禁（匿名登录限流触发，
# 家宽/代理出口均实测命中）。社区实证（zxygithub/baostock blacklist.py 同判）：
# 封禁期继续发登录请求可能延长封禁，数小时~24h 自愈 → 黑名单命中后 2h 内零重试，
# 状态落盘供 sentry/cron 读（避免每轮告警重复探测同一黑名单）。
_BLACKLIST_COOLDOWN = int(os.getenv("BAOSTOCK_BLACKLIST_COOLDOWN", "7200"))
_BLACKLIST_STATE = os.path.join(_WORKSPACE, "data", "runtime", "baostock_blacklist.json")
_LOGIN_TTL = 1800  # 30 分钟重新登录一次

# 会话死亡错误关键词（2026-10-27 故障定性）：
# 服务端会话被踢/连接死亡后，服务端返回「用户未登录」，而本地 _bs_logged_in
# 标志仍在 TTL 内为 True → ensure_login() 直接放行 → 重试永远空转。
# 05:24 事故：登录成功后第 13 只股起连续 24 只全报「用户未登录」×2 重试后放弃。
_SESSION_DEAD_KEYWORDS = ("用户未登录", "登录失效", "会话", "网络接收错误", "接收数据异常")


def _is_session_dead_error(error_msg: str) -> bool:
    """判断错误信息是否指示服务端会话已死亡（需 force_relogin 而非信任本地标志）"""
    if not error_msg:
        return False
    return any(kw in error_msg for kw in _SESSION_DEAD_KEYWORDS)


def _do_login() -> bool:
    """内部登录函数"""
    global _bs_logged_in, _bs_logged_out, _last_login_time, _LAST_LOGIN_FAIL_TIME
    try:
        # 函数体内超时护栏（铁律①）：login 内部新建的 socket 在 guard 生效期间创建，
        # 必然继承超时，不依赖进程级默认值的安装时序
        with network_timeout_guard(_LOGIN_TIMEOUT):
            lg = bs.login()
        if lg.error_code != "0":
            log.error(f"[BS] 登录失败: {lg.error_msg}")
            _LAST_LOGIN_FAIL_TIME = time.time()
            # 10001011 黑名单 → 长退避 + 状态落盘（2026-12-09，见 _BLACKLIST_COOLDOWN 注释）
            if str(getattr(lg, "error_code", "")) == "10001011":
                _record_blacklist(str(lg.error_msg or ""))
            return False
        _bs_logged_in = True
        _bs_logged_out = False  # 2026-12-18：重新登录后重置登出幂等标记
        _last_login_time = time.time()
        _LAST_LOGIN_FAIL_TIME = 0.0
        _harden_socket()  # 登录成功即钉住常驻连接超时（防旧连接先于护栏建立的挂死形态）
        log.info("[BS] 登录成功")
        return True
    except Exception as e:
        log.error(f"[BS] 登录异常: {e}")
        _LAST_LOGIN_FAIL_TIME = time.time()
        return False


def _record_blacklist(msg: str):
    """黑名单命中：写状态文件（幂等，首次命中记 ts）+ log 告警。"""
    try:
        os.makedirs(os.path.dirname(_BLACKLIST_STATE), exist_ok=True)
        st = {"first_seen": None, "last_code": "10001011", "msg": msg[:80]}
        if os.path.exists(_BLACKLIST_STATE):
            try:
                with open(_BLACKLIST_STATE, encoding="utf-8") as f:
                    old = json.load(f)
                if isinstance(old, dict):
                    st["first_seen"] = old.get("first_seen")
            except Exception:
                pass
        if not st["first_seen"]:
            st["first_seen"] = datetime.now().isoformat(timespec="seconds")
        st["last_seen"] = datetime.now().isoformat(timespec="seconds")
        backup_atomic_write(_BLACKLIST_STATE, st, indent=1, ensure_ascii=False)
        log.warning(f"[BS] IP 黑名单(10001011)：长退避 {_BLACKLIST_COOLDOWN}s，状态 {_BLACKLIST_STATE}；封禁期避免重试，数小时~24h 自愈")
    except Exception as e:
        log.warning(f"[BS] 黑名单状态落盘失败(不阻断): {e}")


def get_blacklist_status() -> dict | None:
    """读黑名单状态（sentry/日报用）；未命中/已过退避期返回 None。"""
    try:
        with open(_BLACKLIST_STATE, encoding="utf-8") as f:
            st = json.load(f)
        last = datetime.fromisoformat(st.get("last_seen"))
        if (datetime.now() - last).total_seconds() < _BLACKLIST_COOLDOWN:
            return st
    except Exception:
        pass
    return None


def _session_socket_alive() -> bool:
    """探测 baostock 常驻连接是否仍然可用（2026-12-18 新增）。

    🔴 根因：baostock 的 `logout()` 内部会 `default_socket.close()`（关 fd），
    但**外部裸调 `bs.logout()` 不会同步 bs_session 的 `_bs_logged_in` 标记**，
    → 下轮 `ensure_login()` 误判「已登录」而不重建连接
    → 后续查询全部 `Bad file descriptor` + 「接收数据异常」
    （12-18 liq 重跑实测刷屏 232 次）。

    探针语义：
      - default_socket 不存在/为 None → 未登录（False）
      - fd 已关闭（`fileno()` 抛 OSError / 返回 -1）→ 死（False）
      - fd 有效 → 活（True）

    用 `os.fstat(fd)` 做真实有效性检查（比 `sock._closed` 属性更可靠：
    库内可能不设该属性，而 fd 被 close 后 os.fstat 立即抛 OSError）。
    """
    try:
        import baostock.common.context as _bs_ctx
        sock_obj = getattr(_bs_ctx, "default_socket", None)
        if sock_obj is None:
            return False
        fd = sock_obj.fileno()
        if fd is None or fd < 0:
            return False
        os.fstat(fd)  # 真实 fd 有效性检查（close 后抛 OSError）
        return True
    except (OSError, ValueError, AttributeError):
        return False
    except Exception as e:
        log.debug("[BS] 会话活性探测异常（按不活处理）: %s", e)
        return False


def ensure_login() -> bool:
    """
    确保已登录（线程安全）。
    - 首次调用时登录
    - 超过 TTL 自动重新登录
    - 并发调用只登录一次
    - 黑名单长退避：10001011 命中后 _BLACKLIST_COOLDOWN 内零重试（防延长封禁）
    - 🔴 2026-12-18 新增：**会话活性探测**——标记说已登录但底层 socket 已被
      外部裸 logout 关掉时，主动重建连接（防 Bad file descriptor 刷屏）
    """
    global _bs_logged_in, _bs_logged_out, _last_login_time
    with _bs_lock:
        if _bs_logged_in and (time.time() - _last_login_time < _LOGIN_TTL):
            # 🔴 活性探测：标记与底层 socket 可能不同步（外部裸 logout）
            if _session_socket_alive():
                return True
            log.warning("[BS] 登录标记有效但底层 socket 已失效（外部裸 logout？），强制重建连接")
            _bs_logged_in = False
            _bs_logged_out = True
        # 负缓存：失败冷却期内直接返回，不重复发起 ~60s 的失败登录
        if time.time() - _LAST_LOGIN_FAIL_TIME < _LOGIN_FAIL_COOLDOWN:
            return False
        # 黑名单长退避（2026-12-09）：退避期内零网络请求（判据=状态文件 last_seen，
        # 不依赖 _LAST_LOGIN_FAIL_TIME——调用方可能已重置该值）
        _bl = get_blacklist_status()
        if _bl:
            return False
        return _do_login()


def logout() -> None:
    """显式登出（进程退出时由 atexit 自动调用）。

    🔴 2026-12-18 幂等修复：原实现只看 _bs_logged_in 标志，而调用方可能已经
    裸调过 bs.logout()（标志未清）→ atexit 再登出一次 → baostock 库内
    socket fd 已关 → "[Errno 9] Bad file descriptor / 接收数据异常"。
    修法：登出后置 _bs_logged_in=False，且用 _bs_logged_out 标记做二次保护；
    同时吞掉 fd 类异常（登出失败不应阻断业务流程）。
    """
    global _bs_logged_in, _bs_logged_out
    with _bs_lock:
        if _bs_logged_out:
            return  # 已登出过，幂等跳过（防 atexit 二次登出）
        if _bs_logged_in:
            # 🔴 2026-12-18：fd 可能已被外部裸 logout 关掉（baostock 的 logout()
            # 内部会 default_socket.close()）。对已关 fd 再调 bs.logout() 会先走
            # 网络 I/O → 报 Bad file descriptor。先查活性，死了直接清标记。
            if _session_socket_alive():
                try:
                    bs.logout()
                    log.info("[BS] 已登出")
                except Exception as e:
                    log.debug("[BS] 登出异常（忽略）: %s", e)
            else:
                log.info("[BS] 底层 socket 已失效，跳过 logout 报文（仅清标记）")
            _bs_logged_in = False
        _bs_logged_out = True


def force_relogin() -> bool:
    """强制重登（2026-11-05 新增）：TTL 内连接半死时 ensure_login 会误报已登录，
    批量拉取方遇连续失败应调此函数重建会话（logout + 重新 login，忽略负缓存冷却）。
    2026-12-05: 补 global _bs_logged_in（缺声明导致 UnboundLocalError，所有调用点连带炸）。
    2026-12-18: 补 global _bs_logged_out（登出幂等标记）——logout() 置位后，
    重新登录必须清标记，否则后续 logout() 会被幂等跳过，连接不释放。
    2026-12-18: 裸 bs.logout() 前先查 socket 活性（fd 已被外部关掉时跳过网络 I/O）。"""
    global _bs_logged_in, _bs_logged_out, _last_login_time, _LAST_LOGIN_FAIL_TIME
    with _bs_lock:
        if _bs_logged_in:
            if _session_socket_alive():
                try:
                    bs.logout()
                except Exception as e:
                    log.debug("[BS] force_relogin 登出异常（忽略）: %s", e)
            _bs_logged_in = False
        _bs_logged_out = True
    _LAST_LOGIN_FAIL_TIME = 0.0   # 清负缓存，允许立即重试登录
    ok = _do_login()
    if ok:
        _last_login_time = time.time()
    return ok


def query_history_k_data_plus(*args, **kwargs):
    """
    代理 bs.query_history_k_data_plus，自动保证登录态。
    用法与原接口完全一致。
    如果登录失败返回 None。
    """
    if not ensure_login():
        log.error("[BS] 登录失败，无法执行查询")
        return None
    _harden_socket()  # 查询前自愈：防外部代码换入无超时的常驻连接
    # 函数体内超时护栏（铁律①）：兜住库内新建 socket 的路径；
    # 常驻连接本身的 recv 上限由 _harden_socket 钉住，与 guard 互补
    # T2-3 线程安全：bs 全局会话非线程安全，RLock 串行化底层查询
    # （并发扫描时新浪 HTTP 主源照常并行，仅 baostock 降级链串行）
    with _bs_lock:
        with network_timeout_guard(_QUERY_TIMEOUT):
            return bs.query_history_k_data_plus(*args, **kwargs)


def _query_with_hardened_session(func, *args, **kwargs):
    """通用加固查询包装（2026-12-18 新增）。

    与 query_history_k_data_plus 同款防线，但适用于任意 bs 查询函数：
      1. ensure_login() 保证登录态（TTL 内复用，超时重登）
      2. _harden_socket() 自愈常驻连接的 recv 超时
      3. network_timeout_guard(_QUERY_TIMEOUT) 兜住库内新建 socket 的路径
      4. _bs_lock 串行化（baostock 全局会话非线程安全）

    🔴 背景：universe_filter.fetch_all_market_basic 原来裸调 bs.query_all_stock /
    bs.query_stock_basic，绕过全部防线。12-12 与 weekly-backtest-pipeline 同刻并发时
    被踢会话 → 服务端 EOF → baostock 库内 while True recv() 不检查 b'' → CPU 空转
    永不返回 → 撞满 cron 2700s SIGTERM（universe-weekly-refresh 连挂 4 次）。
    """
    if not ensure_login():
        log.error("[BS] 登录失败，无法执行查询 %s", getattr(func, "__name__", func))
        return None
    _harden_socket()
    with _bs_lock:
        with network_timeout_guard(_QUERY_TIMEOUT):
            return func(*args, **kwargs)


def query_all_stock(*args, **kwargs):
    """代理 bs.query_all_stock（全市场当日快照），带超时守卫。"""
    return _query_with_hardened_session(bs.query_all_stock, *args, **kwargs)


def query_stock_basic(*args, **kwargs):
    """代理 bs.query_stock_basic（全量基础信息，含上市日期），带超时守卫。"""
    return _query_with_hardened_session(bs.query_stock_basic, *args, **kwargs)


def query_history_k_data_plus_retry(*args, max_retries: int = 3, wait_seconds: float = 2.0, **kwargs):
    """
    带重试的查询，自动处理网络抖动。
    返回结果对象或 None（失败时）。
    """
    import socket
    for attempt in range(max_retries):
        # 确保登录
        if not ensure_login():
            log.warning(f"[BS] 登录失败，重试 {attempt+1}/{max_retries}")
            time.sleep(wait_seconds)
            continue
        
        try:
            rs = query_history_k_data_plus(*args, **kwargs)
            if rs is not None and rs.error_code == "0":
                return rs
            elif rs is not None:
                log.warning(f"[BS] 查询错误: {rs.error_msg}, 重试 {attempt+1}/{max_retries}")
                # 会话死亡自愈（2026-10-27 事故修复）：服务端踢线后本地登录标志是假的，
                # ensure_login() 会因 TTL 未到直接放行 → 重试永远复现同一错误。
                # 检测到会话类错误时强制重新登录，打破假登录态循环。
                if _is_session_dead_error(rs.error_msg):
                    log.warning("[BS] 检测到会话死亡错误，强制重新登录...")
                    force_relogin()
            else:
                log.warning(f"[BS] 查询返回 None, 重试 {attempt+1}/{max_retries}")
        except (socket.timeout, TimeoutError, OSError) as e:
            log.warning(f"[BS] 网络异常: {e}, 重试 {attempt+1}/{max_retries}")
        except Exception as e:
            log.warning(f"[BS] 查询异常: {e}, 重试 {attempt+1}/{max_retries}")
        time.sleep(wait_seconds)
    return None


# 注：本文件曾有第二个简化版 force_relogin 定义在文件尾部，遮蔽本实现（等于
# 负缓存清理+logout 全部失效的潜伏 bug）；2026-12-04 已删除遮蔽版，恢复本实现。

# 进程退出时自动登出
atexit.register(logout)

# 导出常用符号
__all__ = [
    "ensure_login",
    "logout",
    "query_history_k_data_plus",
    "query_history_k_data_plus_retry",
    "get_session_status",
    "force_relogin",
    "SessionContext",
    "baostock_batch_lock",
]


# ══════════════════════════════════════
# 会话上下文管理器（供批量查询显式复用会话）
# ══════════════════════════════════════


class SessionContext:
    """
    会话级上下文管理器：
    - 进入时确保登录（如需则登录）
    - 退出时**不**登出（保持会话复用）
    - 仅在显式调用 logout() 或进程退出时才登出
    """
    def __init__(self, auto_login: bool = True):
        self.auto_login = auto_login
        self._logged_in_at_entry = False
    
    def __enter__(self):
        if self.auto_login:
            with _bs_lock:
                self._logged_in_at_entry = _bs_logged_in
                if not _bs_logged_in:
                    _do_login()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        # 故意不登出，保持会话复用
        pass


@contextmanager
def session_scope(auto_login: bool = True):
    """便捷函数：with session_scope(): ..."""
    ctx = SessionContext(auto_login=auto_login)
    try:
        yield ctx
    finally:
        pass  # 不登出


def get_session_status() -> dict:
    """返回当前会话状态（供健康检查/监控）"""
    with _bs_lock:
        return {
            "logged_in": _bs_logged_in,
            "last_login_time": _last_login_time,
            "ttl_remaining_sec": max(0, _LOGIN_TTL - (time.time() - _last_login_time)) if _bs_logged_in else 0,
        }
