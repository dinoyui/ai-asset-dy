"""把项目打成可直接分发给同事的 zip（Windows / macOS 通用）。

用法：
    python scripts/package.py                         # 生成 release/ai-video-assets-日期.zip
    python scripts/package.py --output /tmp/dev.zip   # 指定输出路径
    python scripts/package.py --with-db --with-uploads  # 连本地数据库与上传文件一起打包

默认排除（避免把本机数据发给别人）：
- 前端/后端依赖（node_modules、.venv）、缓存与日志
- 运行期数据库 backend/ai_video_assets.db 及其 WAL
- 抖音登录态目录 backend/data/
- 用户上传文件 backend/uploads/
- 本机工具目录 .trae/ 与本次生成的 release/
"""
import argparse
import fnmatch
import os
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREFIX = "ai-video-assets"
DB_FILE = "backend/ai_video_assets.db"

# 任意层级都跳过的目录名
SKIP_DIR_NAMES = {
    ".git", ".idea", ".vscode", ".trae",
    "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache",
    ".venv", "venv", "env",
}
# 相对项目根目录跳过的目录
SKIP_DIR_RELS = {"release", "backend/data"}

SKIP_FILE_PATTERNS = [
    "*.pyc", "*.pyo", "*.log", "*.tmp", "*.swp",
    "*.db-wal", "*.db-shm", "*.db-journal",
    ".DS_Store", "Thumbs.db",
    "tok.txt", ".env", ".env.*",
    "service-config.bat",        # 记录本机 Python 路径，由 Windows 安装脚本生成
    "frontend/vite.config.js.timestamp-*",
]


def should_skip_dir(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return name in SKIP_DIR_NAMES or rel in SKIP_DIR_RELS


def should_skip_file(rel: str, include_db: bool, include_uploads: bool) -> bool:
    if rel == DB_FILE and not include_db:
        return True
    if rel.startswith("backend/uploads/") and not include_uploads:
        return True
    name = rel.rsplit("/", 1)[-1]
    return any(
        fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(name, pattern)
        for pattern in SKIP_FILE_PATTERNS
    )


def collect(include_db: bool, include_uploads: bool):
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dir_path = Path(dirpath)
        rel_dir = dir_path.relative_to(ROOT).as_posix()
        rel_dir = "" if rel_dir == "." else rel_dir

        kept = []
        for name in dirnames:
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if should_skip_dir(rel):
                continue
            if rel == "backend/uploads" and not include_uploads:
                continue
            kept.append(name)
        dirnames[:] = kept

        for name in filenames:
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if should_skip_file(rel, include_db, include_uploads):
                continue
            files.append((rel, dir_path / name))
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="打包项目分发给同事")
    parser.add_argument("--output", default="", help="输出 zip 路径，默认 release/ai-video-assets-日期.zip")
    parser.add_argument("--with-db", action="store_true", help="打包当前数据库（含业务数据，谨慎）")
    parser.add_argument("--with-uploads", action="store_true", help="打包上传文件（含业务图片，谨慎）")
    args = parser.parse_args()

    output = Path(args.output) if args.output else (
        ROOT / "release" / f"ai-video-assets-{datetime.now():%Y%m%d-%H%M}.zip"
    )
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    files = collect(args.with_db, args.with_uploads)
    if not files:
        raise SystemExit("没有可打包的文件")

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, path in files:
            zf.write(path, f"{PREFIX}/{rel}")

    size_mb = output.stat().st_size / 1024 / 1024
    print(f"[package] 已生成：{output}")
    print(f"[package] 文件数：{len(files)}，大小：{size_mb:.1f} MB")
    if not args.with_db:
        print("[package] 未包含运行期数据库：同事首次启动会自动创建空库与 admin / admin123456")
    if not args.with_uploads:
        print("[package] 未包含上传文件（backend/uploads）")
    if args.with_db and not args.with_uploads:
        print("[package] 注意：包含数据库但未包含上传文件，库中引用的图片可能 404；需要时请加 --with-uploads")
    print("[package] 未包含 node_modules / .venv / 抖音登录态，同事需先安装依赖：")
    print("  macOS / Linux：python3 -m venv .venv && source .venv/bin/activate")
    print("                 python scripts/dev.py --install-browser")
    print("  Windows      ：py -3 -m venv .venv && .venv\\Scripts\\activate")
    print("                 python scripts\\dev.py --install-browser")


if __name__ == "__main__":
    main()
