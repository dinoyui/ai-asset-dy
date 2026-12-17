"""跨平台开发启动脚本（macOS / Linux / Windows）。

一条命令完成：检查环境 → 按需安装依赖 → 同时启动后端与前端开发服务器。

用法：
    python3 scripts/dev.py                # 启动开发环境（自动装缺失依赖）
    python3 scripts/dev.py --check        # 只检查环境，不启动
    python3 scripts/dev.py --no-install   # 缺依赖时直接报错，不自动安装
    python3 scripts/dev.py --no-reload    # 后端关闭热重载

后端：http://127.0.0.1:8000（API /api，健康检查 /api/health）
前端：http://localhost:5173（Vite 热更新，/api 与 /uploads 已代理到后端）
"""
import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
PY = sys.executable

REQUIRED_MODULES = "fastapi, uvicorn, sqlalchemy, jwt, multipart"


def log(msg: str) -> None:
    print(f"[dev] {msg}", flush=True)


def fail(msg: str, code: int = 1):
    log(f"错误：{msg}")
    sys.exit(code)


def find_node() -> str:
    """PATH 优先，其次探测各系统常见安装位置。"""
    exe = shutil.which("node")
    if exe:
        return exe
    home = os.path.expanduser("~")
    candidates = []
    if os.name == "nt":
        candidates += [
            os.path.join(home, ".workbuddy", "binaries", "node", "versions", "22.22.2-6", "node.exe"),
            os.path.join(home, ".workbuddy", "binaries", "node", "versions", "22.22.2", "node.exe"),
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
        ]
        versions_root = os.path.join(home, ".workbuddy", "binaries", "node", "versions")
        if os.path.isdir(versions_root):
            for name in sorted(os.listdir(versions_root), reverse=True):
                candidates.append(os.path.join(versions_root, name, "node.exe"))
    else:
        candidates += [
            "/opt/homebrew/bin/node",  # macOS Apple Silicon
            "/usr/local/bin/node",     # macOS Intel / Linux
            "/usr/bin/node",
            os.path.join(home, ".nvm", "current", "bin", "node"),
            os.path.join(home, ".volta", "bin", "node"),
        ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            return exe
    return ""


def find_npm(node: str) -> str:
    exe = shutil.which("npm")
    if exe:
        return exe
    if node:
        node_dir = os.path.dirname(node)
        for name in ("npm", "npm.cmd", "npm.exe"):
            candidate = os.path.join(node_dir, name)
            if os.path.isfile(candidate):
                return candidate
    return ""


def version(cmd: list) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        text = (out.stdout or out.stderr or "").strip().splitlines()
        return text[0] if text and out.returncode == 0 else ""
    except Exception:
        return ""


def backend_deps_ok() -> bool:
    try:
        return subprocess.run(
            [PY, "-c", f"import {REQUIRED_MODULES}"],
            cwd=BACKEND, capture_output=True, timeout=60,
        ).returncode == 0
    except Exception:
        return False


def playwright_browsers_dir() -> Path:
    override = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    return Path.home() / ".cache" / "ms-playwright"


def playwright_installed() -> bool:
    root = playwright_browsers_dir()
    if not root.is_dir():
        return False
    return any(p.name.startswith("chromium-") for p in root.iterdir() if p.is_dir())


def ensure_backend_deps(auto_install: bool) -> None:
    if backend_deps_ok():
        log("后端依赖：已就绪")
        return
    if not auto_install:
        fail("后端依赖缺失，请执行：python -m pip install -r backend/requirements.txt")
    log("后端依赖缺失，正在安装 …")
    subprocess.check_call([PY, "-m", "pip", "install", "-r", str(BACKEND / "requirements.txt")], cwd=BACKEND)


def ensure_frontend_deps(npm: str, auto_install: bool) -> None:
    if (FRONTEND / "node_modules").is_dir():
        log("前端依赖：已就绪")
        return
    if not auto_install:
        fail("前端依赖缺失，请执行：cd frontend && npm install")
    log("前端依赖缺失，正在安装（首次约 1～3 分钟）…")
    subprocess.check_call([npm, "install"], cwd=FRONTEND)


def check_env() -> None:
    py_ver = version([PY, "--version"])
    log(f"Python：{py_ver or sys.version.split()[0]}（{PY}）")
    node = find_node()
    if not node:
        fail("未找到 Node.js，请先安装 Node.js ≥ 18（macOS 可用 brew install node）")
    npm = find_npm(node)
    if not npm:
        fail("未找到 npm，请确认 Node.js 安装完整")
    log(f"Node：{version([node, '-v']) or '未知'}（{node}）")
    log(f"npm：{version([npm, '-v']) or '未知'}（{npm}）")
    log(f"后端依赖：{'已就绪' if backend_deps_ok() else '缺失'}")
    log(f"前端依赖：{'已就绪' if (FRONTEND / 'node_modules').is_dir() else '缺失'}")
    if playwright_installed():
        log("Playwright Chromium：已安装")
    else:
        log("Playwright Chromium：未检测到，需要抖音扫码/采集时执行：")
        log("    cd frontend && npx playwright install chromium")


def start(cmd: list, cwd: Path, env: dict) -> subprocess.Popen:
    kwargs = {"cwd": str(cwd), "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True, timeout=15,
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass


def wait_health(url: str, timeout: int = 40) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 视频资产管理 · 跨平台开发启动")
    parser.add_argument("--check", action="store_true", help="只检查环境，不启动")
    parser.add_argument("--no-install", action="store_true", help="缺依赖时不自动安装")
    parser.add_argument("--no-reload", action="store_true", help="后端关闭热重载")
    parser.add_argument("--install-browser", action="store_true",
                        help="安装 Playwright Chromium（抖音扫码/采集需要）")
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--frontend-port", type=int, default=5173)
    args = parser.parse_args()

    if args.check:
        check_env()
        return

    node = find_node()
    if not node:
        fail("未找到 Node.js，请先安装 Node.js ≥ 18（macOS 可用 brew install node）")
    npm = find_npm(node)
    if not npm:
        fail("未找到 npm，请确认 Node.js 安装完整")

    ensure_backend_deps(auto_install=not args.no_install)
    ensure_frontend_deps(npm, auto_install=not args.no_install)

    env = dict(os.environ)
    node_dir = os.path.dirname(node)
    if node_dir and node_dir not in env.get("PATH", ""):
        env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")
    env["PYTHONUNBUFFERED"] = "1"

    if args.install_browser and not playwright_installed():
        log("安装 Playwright Chromium（首次需下载，约 1～3 分钟）…")
        try:
            subprocess.check_call(
                [npm, "exec", "--yes", "playwright", "install", "chromium"],
                cwd=FRONTEND, env=env,
            )
        except subprocess.CalledProcessError:
            log("浏览器内核安装失败，可稍后在「我的账号」页点「一键修复环境」，或手动执行：")
            log("    cd frontend && npx playwright install chromium")

    backend_cmd = [
        PY, "-m", "uvicorn", "app.main:app",
        "--host", "127.0.0.1", "--port", str(args.backend_port),
    ]
    if not args.no_reload:
        backend_cmd.append("--reload")
    frontend_cmd = [npm, "run", "dev", "--", "--port", str(args.frontend_port)]

    log("启动后端 …")
    backend = start(backend_cmd, BACKEND, env)
    log("启动前端 …")
    frontend = start(frontend_cmd, FRONTEND, env)

    health = f"http://127.0.0.1:{args.backend_port}/api/health"
    try:
        if not wait_health(health):
            log("后端 40 秒内未就绪，请查看上方日志")
        else:
            log(f"后端：http://127.0.0.1:{args.backend_port}  （健康检查 {health}）")
        log(f"前端：http://localhost:{args.frontend_port}")
        if not playwright_installed():
            log("提示：抖音扫码/采集需要浏览器内核，执行 cd frontend && npx playwright install chromium")
        log("按 Ctrl+C 退出（会同时停止前后端）")
        while True:
            time.sleep(1)
            if backend.poll() is not None:
                log(f"后端进程已退出（code={backend.returncode}），停止前端")
                break
            if frontend.poll() is not None:
                log(f"前端进程已退出（code={frontend.returncode}），停止后端")
                break
    except KeyboardInterrupt:
        log("收到退出信号，正在停止 …")
    finally:
        stop(frontend)
        stop(backend)
        log("已停止")


if __name__ == "__main__":
    main()
