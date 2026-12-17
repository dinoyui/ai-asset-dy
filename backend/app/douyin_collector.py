"""抖音数据采集层（多通道 + 优雅降级）。

背景
----
抖音对网页端有较强的反爬风控：匿名直连 `douyin.com/video/<id>` 与
`aweme/v1/web/...` 系列接口在很多出口 IP 上会被重定向到滑块验证页。
因此这里不假设「一条接口就能打通」，而是准备三条通道，逐级降级：

1. `official`  抖音开放平台（需用户自行申请 app_id / app_secret 并授权）
   —— 最稳定、合规、可定时轮询，优先级最高。
2. `browser`   Playwright 浏览器通道（复用前端已安装的 playwright，
   持久化登录态，用户扫码一次即可）—— 无需企业资质，适合中小账号。
3. `manual`    手工录入兜底 —— 任何通道失败时接口都会返回明确的
   `manual_required` 提示，前端引导用户手填，绝不静默失败。

对外只暴露两个能力：
- `fetch_account(query)`   按抖音号 / sec_uid / 主页链接取账号资料
- `fetch_video(url)`       按作品链接取视频数据（播放/点赞/评论/转发）
"""
import json
import os
import queue
import re
import shutil
import ssl
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Callable, Optional

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# 抖音短链 / 长链 / 主页链接
VIDEO_ID_PATTERN = re.compile(r"/video/(\d+)")
SEC_UID_PATTERN = re.compile(r"(MS4wLjABAAAA[A-Za-z0-9_\-]+)")
SHORT_CODE_PATTERN = re.compile(r"https?://v\.douyin\.com/([A-Za-z0-9_-]+)/?")
DOYIN_UID_PATTERN = re.compile(r"^[A-Za-z0-9._\-]{3,60}$")

# 浏览器（Playwright）通道的 Node 脚本与登录态目录
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_COLLECTOR_SCRIPT = os.path.join(_BASE_DIR, "collector", "douyin_collect.mjs")
# 登录态目录可用环境变量覆盖：迁移时若把 data/ 单独挂载，指定 AVM_PROFILE_ROOT 即可
_PROFILE_DIR = os.environ.get("AVM_PROFILE_DIR", "").strip() or os.path.join(
    _BASE_DIR, "data", "douyin_profile")
# 多账号：每个抖音号一个独立持久化登录态目录；未单独登录时回退到公共目录
_PROFILE_ROOT = os.environ.get("AVM_PROFILE_ROOT", "").strip() or os.path.join(
    _BASE_DIR, "data", "douyin_profiles")
# 采集脚本复用前端 node_modules 里的 playwright；迁移可用 AVM_NODE_MODULES 指向独立安装位置
_NODE_MODULES = os.environ.get("AVM_NODE_MODULES", "").strip() or os.path.join(
    os.path.dirname(_BASE_DIR), "frontend", "node_modules")


def _node_bin() -> str:
    """解析 node 可执行文件绝对路径（跨平台）。

    常规安装时 PATH 里就有 node；后台服务 / 计划任务只继承系统 PATH 时，
    再按当前操作系统探测常见安装位置：
    - macOS：Homebrew（/opt/homebrew、/usr/local）、nvm、volta
    - Linux：/usr/bin、/usr/local/bin
    - Windows：WorkBuddy 内置 Node、官方安装目录
    """
    override = os.environ.get("AVM_NODE_BIN", "").strip()
    if override and os.path.isfile(override):
        return override
    from_path = shutil.which("node")
    if from_path:
        return from_path
    home = os.path.expanduser("~")
    candidates = []
    if os.name == "nt":
        candidates += [
            os.path.join(home, ".workbuddy", "binaries", "node", "versions", "22.22.2-6", "node.exe"),
            os.path.join(home, ".workbuddy", "binaries", "node", "versions", "22.22.2", "node.exe"),
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
        ]
        # 兜底：扫描 WorkBuddy 的 versions 目录，取任意一个可用 node.exe
        versions_root = os.path.join(home, ".workbuddy", "binaries", "node", "versions")
        if os.path.isdir(versions_root):
            for name in sorted(os.listdir(versions_root), reverse=True):
                exe = os.path.join(versions_root, name, "node.exe")
                if os.path.isfile(exe):
                    candidates.append(exe)
    else:
        candidates += [
            "/opt/homebrew/bin/node",  # macOS Apple Silicon
            "/usr/local/bin/node",     # macOS Intel / Linux 手动安装
            "/usr/bin/node",           # Linux 包管理器
            os.path.join(home, ".nvm", "current", "bin", "node"),
            os.path.join(home, ".volta", "bin", "node"),
        ]
    for exe in candidates:
        if os.path.isfile(exe):
            return exe
    raise CollectError(
        "未找到 Node.js 可执行文件，浏览器采集无法启动",
        channel="browser",
        manual_hint="请确认 Node.js 已安装，或设置环境变量 AVM_NODE_BIN 指向 node 可执行文件的完整路径",
    )


def _profile_dir(profile_key: str = "", dedicated: bool = False) -> str:
    """把账号标识映射为安全的本地目录；没有独立目录时复用公共登录态。

    dedicated=True 用于首次扫码：直接分配账号专属目录，不回退公共目录。
    """
    key = re.sub(r"[^A-Za-z0-9_-]", "", str(profile_key or ""))[:60]
    if not key:
        return _PROFILE_DIR
    target = os.path.join(_PROFILE_ROOT, key)
    if not dedicated and not os.path.isdir(target):
        return _PROFILE_DIR
    return target


def move_profile(old_key: str, new_key: str) -> None:
    """扫码登录用临时 profile 完成，拿到账号 ID 后把登录态目录改名为账号专属目录。

    目标目录已存在时按文件覆盖合并，不整目录删除：profile 内含大量小文件，
    批量删除会被运行环境的删除守卫拦截并抛 SystemExit，导致扫码接口 500。
    """
    src = _profile_dir(old_key, dedicated=True)
    dst = _profile_dir(new_key, dedicated=True)
    if not os.path.isdir(src) or os.path.abspath(src) == os.path.abspath(dst):
        return
    if os.path.isdir(dst):
        # 目标已存在：逐文件覆盖（新登录态为准），全程不整目录删除，
        # 避免触发运行环境的批量删除守卫。
        try:
            for root, _dirs, files in os.walk(src):
                rel = os.path.relpath(root, src)
                target_dir = dst if rel == "." else os.path.join(dst, rel)
                os.makedirs(target_dir, exist_ok=True)
                for name in files:
                    try:
                        shutil.copy2(os.path.join(root, name), os.path.join(target_dir, name))
                    except Exception:
                        pass
        except Exception:
            pass
    else:
        shutil.move(src, dst)


def new_temp_profile_key() -> str:
    """生成一次性的扫码 profile 标识，登录成功后迁移到账号专属目录。"""
    return f"pending_{int(time.time() * 1000)}"


class CollectError(Exception):
    """采集失败（携带面向用户的中文提示与建议的降级方式）。"""

    def __init__(self, message: str, channel: str = "", manual_hint: str = ""):
        super().__init__(message)
        self.message = message
        self.channel = channel
        self.manual_hint = manual_hint
        self.need_login = False  # 是否需要用户扫码 / 过滑块验证


# ---------------------------------------------------------------- 基础工具
def _http_get(url: str, headers: Optional[dict] = None, timeout: int = 10) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        req = urllib.request.Request(url, headers=headers or {"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    finally:
        socket.setdefaulttimeout(old_timeout)


def expand_short_url(url: str, timeout: int = 8) -> tuple:
    """展开抖音短链，返回 (最终地址, video_id, sec_uid)。"""
    url = (url or "").strip()
    if not url:
        return "", "", ""
    if "v.douyin.com" in url:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                final = resp.geturl()
        except Exception:
            return url, "", ""
    else:
        final = url
    m = VIDEO_ID_PATTERN.search(final)
    vid = m.group(1) if m else ""
    m2 = SEC_UID_PATTERN.search(final)
    sec = m2.group(1) if m2 else ""
    return final, vid, sec


def _extract_douyin_ids(text: str) -> dict:
    """从任意文本里抽取抖音号 / sec_uid / 作品 ID / 主页链接。"""
    out = {"video_id": "", "sec_uid": "", "short_code": "", "url": "", "raw_uid": "", "home_url": ""}
    if not text:
        return out
    text = text.strip()
    m = VIDEO_ID_PATTERN.search(text)
    if m:
        out["video_id"] = m.group(1)
        out["url"] = f"https://www.douyin.com/video/{m.group(1)}"
    m = SEC_UID_PATTERN.search(text)
    if m:
        out["sec_uid"] = m.group(1)
        out["home_url"] = f"https://www.douyin.com/user/{m.group(1)}"
    m = SHORT_CODE_PATTERN.search(text)
    if m:
        out["short_code"] = m.group(1)
        out["url"] = text
    if not out["video_id"] and not out["sec_uid"] and DOYIN_UID_PATTERN.match(text):
        out["raw_uid"] = text
        # 纯抖音号：走搜索页定位账号（浏览器通道用）
        out["url"] = f"https://www.douyin.com/search/{text}?type=user"
    return out


# ------------------------------------------------------- 通道 1：官方开放平台
def _official_config() -> dict:
    """读取官方通道配置（存 system_settings.douyin_official）。"""
    try:
        from .database import SessionLocal
        from .models import SystemSetting

        db = SessionLocal()
        try:
            row = db.query(SystemSetting).filter(SystemSetting.key == "douyin_official").first()
            if not row or not isinstance(row.value, dict):
                return {}
            return dict(row.value)
        finally:
            db.close()
    except Exception:
        return {}


def _official_token(cfg: dict) -> str:
    """取 access_token：优先用配置里手动填的，否则用 client_credentials 换。"""
    token = (cfg.get("access_token") or "").strip()
    if token:
        return token
    app_id = (cfg.get("app_id") or "").strip()
    app_secret = (cfg.get("app_secret") or "").strip()
    if not (app_id and app_secret):
        return ""
    url = "https://open.douyin.com/oauth/access_token/"
    body = urllib.parse.urlencode(
        {
            "client_key": app_id,
            "client_secret": app_secret,
            "grant_type": "client_credentials",
        }
    ).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as exc:
        raise CollectError(f"抖音开放平台取 token 失败：{exc}", channel="official")
    data = payload.get("data") or {}
    token = data.get("access_token") or payload.get("access_token") or ""
    if not token:
        raise CollectError(
            f"抖音开放平台未返回 token：{payload.get('description') or payload.get('message') or '未知错误'}",
            channel="official",
        )
    return token


def _official_account(query: dict) -> Optional[dict]:
    """官方通道：拉取用户信息与作品数据。"""
    cfg = _official_config()
    if not cfg:
        return None
    token = _official_token(cfg)
    if not token:
        return None

    headers = {"Authorization": f"Bearer {token}", "User-Agent": UA}
    sec_uid = query.get("sec_uid") or ""
    open_id = (cfg.get("open_id") or "").strip()

    # 1) 作品数据（视频 id 直查）
    if query.get("video_id"):
        url = (
            "https://open.douyin.com/data/v1/item/video_data/?item_id="
            f"{query['video_id']}"
        )
        try:
            payload = json.loads(_http_get(url, headers=headers, timeout=12))
        except Exception:
            payload = {}
        items = (payload.get("data") or {}).get("list") or []
        if items:
            it = items[0]
            return {
                "video_id": query["video_id"],
                "title": it.get("title") or it.get("desc") or "",
                "cover": it.get("cover_url") or "",
                "plays": int(it.get("video_play_count") or 0),
                "likes": int(it.get("video_like_count") or 0),
                "comments": int(it.get("video_comment_count") or 0),
                "shares": int(it.get("video_share_count") or 0),
                "channel": "official",
            }

    # 2) 用户数据（粉丝 / 获赞 / 作品数）
    if open_id:
        url = (
            "https://open.douyin.com/data/v1/user/info/?open_id="
            f"{urllib.parse.quote(open_id)}"
        )
        try:
            payload = json.loads(_http_get(url, headers=headers, timeout=12))
        except Exception:
            payload = {}
        lst = (payload.get("data") or {}).get("list") or []
        if lst:
            u = lst[0]
            return {
                "name": u.get("nickname") or "",
                "avatar": u.get("avatar") or u.get("avatar_url") or "",
                "douyin_uid": u.get("unique_id") or u.get("short_id") or "",
                "sec_uid": sec_uid or u.get("sec_uid") or "",
                "followers_count": int(u.get("follower_count") or 0),
                "likes_count": int(u.get("total_liked") or u.get("likes_count") or 0),
                "video_count": int(u.get("aweme_count") or 0),
                "channel": "official",
            }
    return None


# ------------------------------------------------------ 通道 2：Playwright 浏览器
def check_browser_deps() -> dict:
    """纯文件层面的登录环境自检，不启动浏览器（毫秒级，供前端检测阶段调用）。

    返回 ready=是否具备登录所需依赖，以及缺失项的大白话描述。目的是让普通用户
    在检测阶段就知道环境是否就绪，而不是等到点「打开登录窗口」才报错。
    """
    script_ok = os.path.isfile(_COLLECTOR_SCRIPT)
    modules_ok = os.path.isdir(_NODE_MODULES)
    playwright_ok = modules_ok and os.path.isdir(
        os.path.join(_NODE_MODULES, "playwright"))
    missing = []
    if not script_ok:
        missing.append("登录组件")
    if not playwright_ok:
        missing.append("浏览器运行环境")
    return {
        "ready": script_ok and playwright_ok,
        "script_ok": script_ok,
        "modules_ok": modules_ok,
        "playwright_ok": playwright_ok,
        "missing": missing,
    }


def repair_browser_deps() -> dict:
    """一键修复登录环境：安装前端依赖与 Playwright Chromium 内核。

    由路由层放在后台线程执行，避免阻塞接口。全程不向用户暴露命令行。
    依赖前端 package.json 的 playwright 声明，用项目自带 node 的 npm 安装。
    """
    logs = []
    try:
        if check_browser_deps()["ready"]:
            return {"ok": True, "message": "登录环境本来就已就绪，可以直接扫码登录。", "logs": []}
        node = _node_bin()
        node_dir = os.path.dirname(node)
        # npm 与 node 同级；Windows 为 npm.cmd / npm，Linux/mac 为 npm
        npm = None
        for name in ("npm.cmd", "npm", "npm.exe"):
            candidate = os.path.join(node_dir, name)
            if os.path.isfile(candidate):
                npm = candidate
                break
        if not npm:
            npm = shutil.which("npm")
        frontend_dir = os.path.join(os.path.dirname(_BASE_DIR), "frontend")
        if not os.path.isfile(os.path.join(frontend_dir, "package.json")):
            return {"ok": False,
                    "message": "未找到前端项目文件，请把完整部署包交给管理员重新安装。",
                    "logs": logs}

        if not os.path.isdir(_NODE_MODULES):
            logs.append("正在安装登录所需组件（约 1～3 分钟）…")
            proc = subprocess.run(
                [npm, "install"], cwd=frontend_dir,
                capture_output=True, text=True, timeout=900,
                encoding="utf-8", errors="replace",
            )
            if proc.returncode != 0:
                tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
                logs.append("组件安装未成功；请检查服务器网络后重试，或联系管理员。")
                return {"ok": False,
                        "message": "自动安装未完成，请检查服务器网络后重试或联系管理员。",
                        "logs": logs + tail}

        logs.append("正在准备登录浏览器（首次约需下载，可能数分钟）…")
        env = dict(os.environ)
        env["NODE_PATH"] = _NODE_MODULES
        proc = subprocess.run(
            [npm, "exec", "--yes", "playwright", "install", "chromium"],
            cwd=frontend_dir, env=env, capture_output=True, text=True,
            timeout=1200, encoding="utf-8", errors="replace",
        )
        if proc.returncode != 0:
            logs.append("浏览器准备未成功；请检查服务器网络后重试，或联系管理员。")
            return {"ok": False,
                    "message": "浏览器环境未就绪，请检查服务器网络后重试或联系管理员。",
                    "logs": logs}

        ready = check_browser_deps()["ready"]
        logs.append("登录环境已就绪，请重新打开登录窗口。")
        return {"ok": ready, "message": "登录环境已修复，可以扫码登录了。" if ready
                else "安装已完成，但检测仍未通过，请重试或联系管理员。", "logs": logs}
    except Exception as exc:
        logs.append(f"自动修复未能完成：{str(exc)[:120]}")
        return {"ok": False,
                "message": "自动修复未完成，请把提示截图发给管理员处理。",
                "logs": logs}


def detect_login_browser() -> dict:
    """探测系统可用的有头浏览器（Edge → Chrome → 内置 Chromium）。

    登录窗口由服务端在交互桌面会话里新开，不依赖访客当前用的浏览器。
    同时返回依赖自检结果，便于前端在检测阶段就给出友好引导。
    """
    deps = check_browser_deps()
    try:
        data = _run_browser_collector("detect-browser", {}, timeout=30, headless=True)
        return {
            "ok": True,
            "browser": data.get("id") or "chromium",
            "name": data.get("name") or "内置 Chromium",
            "builtin": bool(data.get("builtin", True)),
            "deps": deps,
        }
    except Exception as exc:
        # 探测失败不影响登录：回退内置 Chromium 继续可用
        return {
            "ok": False,
            "browser": "chromium",
            "name": "内置 Chromium（探测失败，将尝试回退）",
            "builtin": True,
            "deps": deps,
            "error": str(exc)[:200],
        }


def _run_browser_collector(
    action: str,
    payload: dict,
    timeout: int = 90,
    headless: bool = True,
    profile_key: str = "",
    dedicated: bool = False,
    qr_callback: Optional[Callable[[dict], None]] = None,
    qr_mode: bool = False,
    proc_holder: Optional[dict] = None,
    browser_callback: Optional[Callable[[dict], None]] = None,
) -> Optional[dict]:
    """调用 Node Playwright 采集脚本，返回解析后的结果（失败返回 None）。

    qr_callback/qr_mode 用于远程扫码：按行读取 stdout，把 `__QR__` 事件
    实时回调给调用方（网页端据此显示二维码），最终一行仍是 JSON 结果。
    browser_callback 用于接收 `__BROWSER__` 事件（实际使用的浏览器名）。
    """
    if not os.path.exists(_COLLECTOR_SCRIPT):
        raise CollectError(
            "登录组件不完整，暂时无法扫码。",
            channel="browser",
            manual_hint="请把提示截图发给管理员，由管理员补全部署包后即可恢复。",
        )
    if not os.path.isdir(_NODE_MODULES):
        raise CollectError(
            "登录环境尚未准备好，暂时无法扫码。",
            channel="browser",
            manual_hint="可在下方点「一键修复」自动完成（约几分钟，需服务器联网）；若修复失败请把提示截图发给管理员。",
        )
    profile = _profile_dir(profile_key, dedicated=dedicated)
    os.makedirs(profile, exist_ok=True)
    env = dict(os.environ)
    env["NODE_PATH"] = _NODE_MODULES
    env["DOYIN_PROFILE_DIR"] = profile
    env["DOYIN_HEADLESS"] = "0" if not headless else "1"
    env["DOYIN_QR_MODE"] = "1" if qr_mode else "0"
    cmd = [_node_bin(), _COLLECTOR_SCRIPT, action]
    cwd = os.path.dirname(_COLLECTOR_SCRIPT)

    if qr_callback is None:
        # 原有调用路径保持不变：一次性收集输出
        try:
            proc = subprocess.run(
                cmd,
                input=json.dumps(payload, ensure_ascii=False),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
                cwd=cwd,
            )
        except subprocess.TimeoutExpired:
            raise CollectError("浏览器采集超时，请确认抖音登录态是否有效", channel="browser")
        except Exception as exc:
            raise CollectError(f"浏览器采集启动失败：{exc}", channel="browser")
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    else:
        # 远程扫码：流式读 stdout，二维码一出现就推送给网页端
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                cwd=cwd,
            )
        except Exception as exc:
            raise CollectError(f"浏览器采集启动失败：{exc}", channel="browser")
        if proc_holder is not None:
            proc_holder["proc"] = proc
        try:
            proc.stdin.write(json.dumps(payload, ensure_ascii=False))
            proc.stdin.close()
        except Exception:
            pass

        lines = []
        line_queue = queue.Queue()

        def _reader():
            try:
                for raw in proc.stdout:
                    line_queue.put(raw)
            finally:
                line_queue.put(None)

        threading.Thread(target=_reader, daemon=True).start()
        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                proc.kill()
                proc.wait()
                raise CollectError("浏览器采集超时，请确认抖音登录态是否有效", channel="browser")
            try:
                raw = line_queue.get(timeout=min(1.0, remaining))
            except queue.Empty:
                continue
            if raw is None:
                break
            line = raw.strip()
            if not line:
                continue
            if line.startswith("__QR__"):
                try:
                    qr_callback(json.loads(line[len("__QR__"):]))
                except Exception:
                    pass
                continue
            if line.startswith("__BROWSER__"):
                if browser_callback is not None:
                    try:
                        browser_callback(json.loads(line[len("__BROWSER__"):]))
                    except Exception:
                        pass
                continue
            lines.append(line)
        try:
            proc.wait(timeout=max(1, int(deadline - time.time())))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise CollectError("浏览器采集超时，请确认抖音登录态是否有效", channel="browser")
        stdout = "\n".join(lines)
        stderr = proc.stderr.read() if proc.stderr else ""

    out = stdout.strip()
    if not out:
        detail = stderr.strip()[-400:]
        raise CollectError(f"浏览器采集无输出：{detail or '未知错误'}", channel="browser")
    try:
        result = json.loads(out.splitlines()[-1])
    except Exception:
        raise CollectError(f"浏览器采集返回无法解析：{out[:200]}", channel="browser")
    if not result.get("ok"):
        exc = CollectError(
            result.get("message") or "浏览器采集失败",
            channel="browser",
            manual_hint=result.get("manual_hint") or "",
        )
        exc.need_login = bool(result.get("need_login"))
        raise exc
    return result.get("data") or {}


# ------------------------------------------------------------ 对外能力封装
def fetch_account(query: str, channel: str = "auto", profile_key: str = "") -> dict:
    """按抖音号 / sec_uid / 主页链接取账号资料，逐级降级。

    channel: auto（依次降级）/ official（仅官方）/ browser（仅浏览器）
    profile_key: 指定发布账号的独立登录态；为空时用公共登录态。
    """
    raw = (query or "").strip()
    if not raw:
        raise CollectError("请输入抖音号或主页链接", manual_hint="请手工填写账号名称与数据")

    ids = _extract_douyin_ids(raw)
    # 主页短链：先展开拿到 sec_uid
    if ids["short_code"] and not ids["sec_uid"] and not ids["video_id"]:
        final, vid, sec = expand_short_url(ids["url"] or raw)
        ids["sec_uid"] = sec
        ids["video_id"] = vid
        if final:
            ids["url"] = final

    errors = []
    want_official = channel in ("auto", "official")
    want_browser = channel in ("auto", "browser")

    # 1) 官方通道
    if want_official:
        try:
            data = _official_account(ids)
            if data:
                data.setdefault("channel", "official")
                return data
            errors.append("官方通道未配置或无授权数据")
        except CollectError as exc:
            errors.append(f"官方通道：{exc.message}")
        except Exception as exc:
            errors.append(f"官方通道异常：{exc}")
    else:
        errors.append("已跳过官方通道")

    # 2) 浏览器通道
    if want_browser:
        try:
            data = _run_browser_collector(
                "account",
                {
                    "url": ids.get("home_url") or ids.get("url") or raw,
                    "sec_uid": ids.get("sec_uid"),
                    "short_code": ids.get("short_code"),
                    "douyin_uid": ids.get("raw_uid") or "",
                },
                profile_key=profile_key,
            )
            if data:
                data["channel"] = "browser"
                return data
            errors.append("浏览器通道未安装或不可用")
        except CollectError as exc:
            errors.append(f"浏览器通道：{exc.message}")
        except Exception as exc:
            errors.append(f"浏览器通道异常：{exc}")
    else:
        errors.append("已跳过浏览器通道")

    raise CollectError(
        "；".join(errors)[:400] or "抖音账号信息获取失败",
        channel="",
        manual_hint="请手工填写账号名称、视频数量、获赞与粉丝数",
    )


def fetch_account_videos(query: str, limit: int = 10, profile_key: str = "") -> dict:
    """按抖音主页链接 / sec_uid / 抖音号批量取账号作品的播放数据。

    官方开放平台需要用户授权与 open_id，这里统一走浏览器通道；
    失败时返回 need_login 标记，前端引导用户完成抖音验证。
    """
    raw = (query or "").strip()
    if not raw:
        raise CollectError(
            "请输入抖音主页链接或抖音号",
            manual_hint="主页链接形如 https://www.douyin.com/user/MS4wLjABAAAA...",
        )
    ids = _extract_douyin_ids(raw)
    target = ids.get("home_url") or ""
    if not target and ids.get("raw_uid"):
        target = f"https://www.douyin.com/search/{ids['raw_uid']}?type=user"
    if not target:
        raise CollectError("未能识别抖音主页", manual_hint="请填写主页链接或抖音号")

    try:
        data = _run_browser_collector(
            "videos",
            {
                "url": target,
                "sec_uid": ids.get("sec_uid") or "",
                "limit": max(1, min(int(limit or 10), 50)),
            },
            timeout=120,
            profile_key=profile_key,
        )
    except CollectError:
        raise
    except Exception as exc:
        raise CollectError(f"作品列表采集异常：{exc}", channel="browser")
    if not data:
        raise CollectError("浏览器通道未返回作品列表", channel="browser")
    data["channel"] = "browser"
    return data


def fetch_creator_data(profile_key: str = "") -> dict:
    """从创作者中心读取本人作品全集、真实可见性与完播率等创作者指标。

    与公开主页采集不同，这里直接读取登录账号自己的作品管理页，隐藏作品也会返回，
    因此隐藏状态来自平台真实字段而非公开列表差集。失败时抛 CollectError。
    """
    try:
        data = _run_browser_collector(
            "creator", {}, timeout=180, profile_key=profile_key
        )
    except CollectError:
        raise
    except Exception as exc:
        raise CollectError(f"创作者数据采集异常：{exc}", channel="browser")
    if not data:
        raise CollectError("创作者中心未返回数据", channel="browser")
    if data.get("need_login"):
        err = CollectError(
            data.get("message") or "创作者中心登录态失效，请重新扫码",
            channel="browser",
        )
        err.need_login = True
        raise err
    # _run_browser_collector 已拆掉外层 {ok, data} 信封：ok=False 在那里就会抛错。
    # 这里只处理它返回的业务数据，不能再按信封取 ok，否则同步永远判失败。
    if not isinstance(data, dict) or not data.get("videos"):
        message = (data.get("message") if isinstance(data, dict) else None) or "创作者中心未返回作品"
        hint = (data.get("manual_hint") if isinstance(data, dict) else None) or "请稍后重试或重新扫码登录"
        raise CollectError(message, channel="browser", manual_hint=hint)
    data["channel"] = "creator"
    return data


def fetch_video(url: str, channel: str = "auto", profile_key: str = "") -> dict:
    """按作品链接取视频数据（播放 / 点赞 / 评论 / 转发）。"""
    raw = (url or "").strip()
    if not raw:
        raise CollectError("请输入抖音作品链接", manual_hint="请手工录入本次数据快照")

    ids = _extract_douyin_ids(raw)
    if ids["short_code"] and not ids["video_id"]:
        final, vid, sec = expand_short_url(ids["url"] or raw)
        ids["video_id"] = vid
        ids["sec_uid"] = sec
        if final:
            ids["url"] = final
    if not ids["video_id"]:
        raise CollectError(
            "未能从链接中识别作品 ID",
            manual_hint="请手工录入本次数据快照",
        )

    errors = []
    want_official = channel in ("auto", "official")
    want_browser = channel in ("auto", "browser")

    # 1) 官方通道：本机官方 CLI（douyin-open-cli）优先，其次旧的开放平台凭据
    if want_official:
        try:
            from .douyin_cli import CliError as CliChannelError
            from .douyin_cli import fetch_owned_video

            cli_data = fetch_owned_video(ids["video_id"])
            if cli_data:
                cli_data["channel"] = "official"
                return cli_data
            errors.append("官方通道：该视频不属于当前授权账号")
        except CliChannelError as exc:
            errors.append(f"官方通道：{exc.message}")
        except Exception as exc:
            errors.append(f"官方通道异常：{exc}")
        try:
            data = _official_account(ids)
            if data and "plays" in data:
                data["channel"] = "official"
                return data
            errors.append("开放平台凭据未配置或缺授权数据")
        except CollectError as exc:
            errors.append(f"开放平台：{exc.message}")
        except Exception as exc:
            errors.append(f"开放平台异常：{exc}")
    else:
        errors.append("已跳过官方通道")

    # 2) 浏览器通道
    if want_browser:
        try:
            data = _run_browser_collector(
                "video",
                {
                    "url": ids.get("url") or raw,
                    "video_id": ids.get("video_id"),
                    "sec_uid": ids.get("sec_uid"),
                },
                profile_key=profile_key,
            )
            if data:
                data["channel"] = "browser"
                return data
            errors.append("浏览器通道未安装或不可用")
        except CollectError as exc:
            errors.append(f"浏览器通道：{exc.message}")
        except Exception as exc:
            errors.append(f"浏览器通道异常：{exc}")
    else:
        errors.append("已跳过浏览器通道")

    raise CollectError(
        "；".join(errors)[:400] or "视频数据获取失败",
        channel="",
        manual_hint="请手工录入本次数据快照",
    )


def check_login_state(profile_key: str = "") -> dict:
    """用已保存的历史登录态静默校验，不抓二维码、不弹窗。

    返回 dict：logged_in=True 表示历史会话仍有效，并尽力带回账号资料；
    logged_in=False / need_login=True 表示需重新扫码。
    """
    result = _run_browser_collector(
        "check",
        {"url": "https://www.douyin.com/", "profile_key": profile_key},
        timeout=90,
        headless=True,
        profile_key=profile_key,
        dedicated=bool(profile_key),
    )
    return result or {}


def import_storage_state(profile_key: str, state: dict) -> dict:
    """把浏览器扩展导出的 storageState 写入账号专属 profile 并校验登录态。

    用户在自己的 Chrome/Edge 里完成扫码与人脸/手机号验证，扩展导出 cookies +
    localStorage；这里复用同一套 Playwright 持久化目录，后续采集无感继承。
    """
    if not profile_key:
        raise CollectError("缺少登录态目标目录", channel="browser")
    result = _run_browser_collector(
        "import-state",
        {"state": state or {}},
        timeout=90,
        headless=True,
        profile_key=profile_key,
        dedicated=True,
    )
    if not result or not result.get("logged_in"):
        raise CollectError(
            "导入的登录态无效或已过期，请在抖音页面重新登录后再导出",
            channel="browser",
            manual_hint="确认扩展导出时抖音页面已登录，且 storageState 包含 sessionid / sessionid_ss",
        )
    return result


def login_douyin(
    profile_key: str = "",
    qr_callback: Optional[Callable[[dict], None]] = None,
    qr_mode: bool = False,
    proc_holder: Optional[dict] = None,
    browser_callback: Optional[Callable[[dict], None]] = None,
) -> dict:
    """扫码登录并把登录态持久化到该账号专属目录。

    qr_mode=True 时打开有头浏览器窗口（优先系统 Edge/Chrome），用户可在窗口里
    扫码 / 过人脸手机号，并通过 qr_callback 把二维码图片回传给网页端兜底。
    返回当前登录用户信息（尽力而为：昵称 / 抖音号 / sec_uid）。
    """
    result = _run_browser_collector(
        "login",
        {"url": "https://www.douyin.com/", "profile_key": profile_key},
        timeout=180,
        headless=not qr_mode,
        profile_key=profile_key,
        dedicated=bool(profile_key),
        qr_callback=qr_callback,
        qr_mode=qr_mode,
        proc_holder=proc_holder,
        browser_callback=browser_callback,
    )
    if not result or not result.get("logged_in"):
        raise CollectError(
            "浏览器未返回有效登录态，已取消建号，请检查部署环境的浏览器依赖",
            channel="browser",
            manual_hint="确认 Node.js/Playwright/Chromium 已安装，且后端进程运行在可打开图形窗口的环境；Linux 无桌面时需配置 Xvfb",
        )
    return result


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
