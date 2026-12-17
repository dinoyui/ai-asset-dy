"""抖音官方 CLI 通道（douyin-open-cli）。

抖音开放平台官方命令行工具，用户扫码授权后可在本机调用开放接口。
当前版本（1.0.12）开放的业务能力：

- ``video list``       自己的作品列表（含点赞 / 评论 / 分享 / 收藏 / 封面 / 标题）
- ``video text``       自己作品的文本
- ``user favorites``   自己收藏的作品

接口边界：官方接口只能查「自己的视频」，对他人作品会返回
``只能查自己的视频``。因此本模块只负责自有作品的直查，匹配不到时由
``douyin_collector`` 回落到浏览器通道。
"""
import json
import os
import shutil
import subprocess
import time
from typing import Optional

# 凭据目录：与 CLI 默认的注册表存储隔离，放在项目 data 下便于迁移与排查
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_AUTH_DIR = os.path.join(_BASE_DIR, "data", "douyin_cli_auth")

# 自有作品列表缓存：解析单条链接不必每次全量翻页
_CACHE_TTL = 600  # 秒
_cache = {"at": 0.0, "items": {}}

_MAX_PAGES = 8
_PAGE_SIZE = 30


class CliError(Exception):
    """官方 CLI 调用失败（携带面向用户的中文提示）。"""

    def __init__(self, message: str, need_login: bool = False):
        super().__init__(message)
        self.message = message
        self.need_login = need_login


def cli_bin() -> str:
    """解析 douyin-open-cli 可执行文件路径（支持环境变量覆盖）。"""
    override = os.environ.get("AVM_DOUYIN_CLI_BIN", "").strip()
    if override and os.path.isfile(override):
        return override
    from_path = shutil.which("douyin-open-cli")
    if from_path:
        return from_path
    home = os.path.expanduser("~")
    candidates = [
        # Windows：安装器默认位置
        os.path.join(home, ".local", "bin", "douyin-open-cli.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "douyin-open-cli", "bin", "douyin-open-cli.exe"),
        # macOS / Linux：常见安装位置（PATH 未命中时兜底）
        os.path.join(home, ".local", "bin", "douyin-open-cli"),
        os.path.join(home, "bin", "douyin-open-cli"),
        "/opt/homebrew/bin/douyin-open-cli",
        "/usr/local/bin/douyin-open-cli",
        "/usr/bin/douyin-open-cli",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            return exe
    return ""


def auth_dir() -> str:
    """凭据目录：环境变量优先，默认项目 data 下（与扫码登录时保持一致）。"""
    override = os.environ.get("DOUYIN_OPEN_CLI_AUTH_DIR", "").strip()
    return override or _DEFAULT_AUTH_DIR


def _run(args: list, timeout: int = 30) -> dict:
    """执行 CLI 子命令，返回 JSON 信封；非零退出时抛 CliError。"""
    exe = cli_bin()
    if not exe:
        raise CliError("未安装 douyin-open-cli，官方通道不可用")
    env = dict(os.environ)
    env["DOUYIN_OPEN_CLI_AUTH_DIR"] = auth_dir()
    os.makedirs(auth_dir(), exist_ok=True)
    kwargs = {}
    if os.name == "nt":
        # 后端常以无窗口方式启动，避免子进程弹出控制台
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [exe] + args,
            capture_output=True,
            timeout=timeout,
            env=env,
            **kwargs,
        )
    except subprocess.TimeoutExpired:
        raise CliError("官方接口响应超时，请稍后重试")
    except Exception as exc:
        raise CliError(f"官方接口启动失败：{exc}")
    stdout = (proc.stdout or b"").decode("utf-8", errors="ignore").strip()
    stderr = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()
    payload = None
    if stdout:
        # 只取最后一行 JSON：升级提示等会写在 stderr 之外的普通行
        for line in reversed(stdout.splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    payload = json.loads(line)
                except Exception:
                    payload = None
                break
    if payload is None:
        detail = (stderr or stdout)[-300:]
        raise CliError(f"官方接口返回无法解析：{detail or '无输出'}")
    if not payload.get("ok"):
        err = payload.get("error") or {}
        code = err.get("code") or ""
        message = err.get("message") or (payload.get("data") or {}).get("err_msg") or "官方接口调用失败"
        need_login = code in ("AUTH_REQUIRED", "AUTH_EXPIRED", "AUTH_REFRESH_FAILED") or "只能查自己的视频" in str(message)
        raise CliError(str(message)[:200], need_login=need_login)
    return payload


def status() -> dict:
    """读取本地授权状态（仅本地检查，无网络请求）。"""
    if not cli_bin():
        return {"installed": False, "authorized": False, "message": "未安装 douyin-open-cli"}
    try:
        payload = _run(["auth", "status"], timeout=15)
    except CliError as exc:
        return {"installed": True, "authorized": False, "message": exc.message}
    data = payload.get("data") or {}
    return {
        "installed": True,
        "authorized": bool(data.get("logged_in")),
        "open_id": data.get("open_id") or "",
        "expires_at": data.get("expires_at") or "",
        "missing_scopes": data.get("missing_scopes") or [],
        "message": "" if data.get("logged_in") else "官方通道未授权，请运行 douyin-open-cli auth login 扫码",
    }


def _norm_item(entry: dict) -> Optional[dict]:
    """把 publish_list 的单条作品归一化为采集层的字段。"""
    info = (entry or {}).get("ItemInfo") or {}
    base = info.get("BaseInfo") or {}
    video_id = str(base.get("Id") or "").strip()
    if not video_id:
        return None
    stats = info.get("StatisticsInfo") or {}
    cover = ((info.get("VideoInfo") or {}).get("Cover") or {})
    covers = cover.get("UrlList") or []
    author = ""
    author_id = ""
    related = entry.get("RelatedUserInfo") or {}
    for value in related.values():
        rbase = (value or {}).get("BaseInfo") or {}
        if rbase.get("Nickname"):
            author = rbase.get("Nickname") or ""
            author_id = rbase.get("OpenUniqueId") or rbase.get("ShortId") or ""
            break
    return {
        "video_id": video_id,
        "title": base.get("ItemTitle") or base.get("Desc") or "",
        "cover": covers[0] if covers else "",
        "plays": 0,  # 官方作品列表接口不返回播放量
        "likes": int(stats.get("DiggCountI64") or 0),
        "comments": int(stats.get("CommentCountI64") or 0),
        "collects": int(stats.get("CollectCount") or 0),
        "shares": int(stats.get("ShareCountI64") or 0),
        "create_time": int(base.get("CreateTime") or 0) or None,
        "author": author,
        "author_id": str(author_id),
        "channel": "official",
    }


def _load_owned_videos(force: bool = False) -> dict:
    """分页拉取自有作品并建立 video_id -> 数据 的索引（带缓存）。"""
    now = time.time()
    if not force and _cache["items"] and now - _cache["at"] < _CACHE_TTL:
        return _cache["items"]

    items = {}
    max_time = int(now * 1000)
    seen = set()
    for _ in range(_MAX_PAGES):
        payload = _run(
            ["video", "list", "--count", str(_PAGE_SIZE), "--max-time", str(max_time)],
            timeout=45,
        )
        body = ((payload.get("data") or {}).get("data") or {})
        aweme_list = body.get("AwemeList") or []
        if not aweme_list:
            break
        for entry in aweme_list:
            item = _norm_item(entry)
            if item and item["video_id"] not in items:
                items[item["video_id"]] = item
        cursor = int(body.get("Cursor") or 0)
        if not body.get("HasMore") or not cursor or cursor in seen or cursor >= max_time:
            break
        seen.add(cursor)
        max_time = cursor

    _cache["at"] = time.time()
    _cache["items"] = items
    return items


def is_owned(video_id: str) -> Optional[bool]:
    """用轻量的文本接口判断作品是否属于当前授权账号。

    返回 True（属于）/ False（明确不属于）/ None（无法判断，继续按列表匹配）。
    """
    try:
        _run(["video", "text", "--video-id", str(video_id)], timeout=20)
        return True
    except CliError as exc:
        if "只能查自己的视频" in exc.message:
            return False
        return None


def fetch_owned_video(video_id: str) -> Optional[dict]:
    """按作品 ID 查自有作品；非自有作品或未授权返回 None。"""
    vid = str(video_id or "").strip()
    if not vid or not cli_bin():
        return None
    state = status()
    if not state.get("authorized"):
        raise CliError(state.get("message") or "官方通道未授权", need_login=True)
    # 非自有作品直接返回，避免为外部链接做整表翻页
    if is_owned(vid) is False:
        return None
    items = _load_owned_videos()
    if vid in items:
        return dict(items[vid])
    # 缓存未命中时强制刷新一次，兼顾刚发布的作品
    items = _load_owned_videos(force=True)
    return dict(items[vid]) if vid in items else None
