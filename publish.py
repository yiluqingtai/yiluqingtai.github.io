#!/usr/bin/env python3
"""
Mac / Linux 通用 Hexo 博客发布助手
- 从 .env / 环境变量读取 API Key（禁止硬编码）
- 自动补全缺失的 categories / tags / excerpt / toc
- 使用 npx hexo 本地预览（默认端口 4000，避开 macOS 5000 端口冲突）
- 自动生成 Conventional Commit 消息并推送至 source 分支触发 GitHub Actions 部署
"""

import argparse
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import frontmatter
import psutil
import yaml
from dotenv import load_dotenv
from openai import OpenAI

ROOT_DIR = Path(__file__).resolve().parent
POSTS_DIR = ROOT_DIR / "source" / "_posts"

load_dotenv(ROOT_DIR / ".env")

API_CONFIGS = {
    "deepseek": {
        "env_key": "DEEPSEEK_API_KEY",
        "base_url": os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    },
    "gemini": {
        "env_key": "GEMINI_API_KEY",
        "base_url": os.getenv(
            "GEMINI_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        ),
        "model": os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash"),
    },
}

HEXO_PORT = int(os.getenv("HEXO_PORT", "4000"))

client = None
MODEL = None
hexo_process = None


def hexo_cmd(*args: str) -> list[str]:
    """优先使用本地 node_modules 里的 hexo（无需全局安装 hexo-cli）"""
    local_bin = ROOT_DIR / "node_modules" / ".bin" / "hexo"
    if local_bin.exists():
        return [str(local_bin), *args]
    if shutil.which("npx"):
        return ["npx", "hexo", *args]
    return ["hexo", *args]


def get_existing_taxonomies() -> tuple[list[str], list[str]]:
    """扫描文章目录，提取已有分类和常用标签，减少碎片化"""
    existing_categories: set[str] = set()
    existing_tags: set[str] = set()
    for path in sorted(POSTS_DIR.glob("*.md")):
        try:
            post = frontmatter.load(path)
        except Exception:
            continue
        cat = post.get("categories")
        if cat:
            if isinstance(cat, str):
                existing_categories.add(cat)
            elif isinstance(cat, list) and cat:
                existing_categories.add(str(cat[0]))
        tags = post.get("tags")
        if isinstance(tags, list):
            for t in tags:
                if t:
                    existing_tags.add(str(t))
        elif isinstance(tags, str) and tags:
            existing_tags.add(tags)
    return sorted(existing_categories), sorted(existing_tags)


def init_client(api_type: str) -> None:
    global client, MODEL
    cfg = API_CONFIGS[api_type]
    api_key = os.getenv(cfg["env_key"], "").strip()
    if not api_key:
        print(
            f"❌ 未检测到环境变量 {cfg['env_key']}。\n"
            f"请在 {ROOT_DIR / '.env'} 中配置（可参考 .env.example），或通过环境变量传入。"
        )
        sys.exit(1)
    MODEL = cfg["model"]
    client = OpenAI(api_key=api_key, base_url=cfg["base_url"])
    print(f"🤖 使用 {api_type} ({MODEL})")


def get_ai_metadata(content: str, existing_cats: list[str], existing_tags: list[str]) -> str:
    """调用 AI 生成分类、标签和摘要"""
    prompt = f"""
你是一个专业的个人博客编辑。请阅读以下文章内容，生成结构化元数据：
1. categories: 1 个最合适的分类（字符串）
2. tags: 2-3 个简洁的标签（列表）
3. excerpt: 80-120 字的精炼摘要，用于首页卡片展示，客观自然、不要夸张空话

【约束条件】：
1. 优先从【已有分类】中选择：{existing_cats}
2. 优先复用【已有标签】中合适的词（避免同类近义标签碎片化）：{existing_tags[:50]}
3. 仅当文章属于全新领域时才创建新分类或新标签。

请直接以纯 YAML 格式返回，不要带额外说明。

文章内容：
{content[:2500]}
"""
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content or ""


def get_ai_commit_message(changes: str) -> str:
    """调用 AI 根据变动生成 Git Commit 消息"""
    prompt = f"""
请根据以下博客仓库的变动生成一条简洁的 Git Commit 消息。
要求：
1. 使用 Conventional Commits 规范（例如：docs: add post about docker）
2. 只有一行，不带引号和多余解释
3. 使用简洁英文

变动摘要：
{changes[:2000]}
"""
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    msg = (response.choices[0].message.content or "docs: update blog").strip()
    return msg.splitlines()[0].strip().strip('"').strip("'")


def process_posts() -> list[str]:
    """扫描 source/_posts，自动补全缺少 categories/tags/excerpt 的文章"""
    existing_cats, existing_tags = get_existing_taxonomies()
    updated_titles: list[str] = []

    for path in sorted(POSTS_DIR.glob("*.md")):
        post = frontmatter.load(path)
        needs_meta = (
            not post.get("categories")
            or not post.get("tags")
            or not post.get("excerpt")
        )
        if not needs_meta:
            continue

        print(f"✨ 正在为文章 [{path.name}] 补全元数据...")
        try:
            raw = get_ai_metadata(post.content, existing_cats, existing_tags).strip()
            if raw.startswith("```"):
                lines = raw.splitlines()
                raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

            ai_metadata = yaml.safe_load(raw)
            if not isinstance(ai_metadata, dict):
                print(f"⚠️ AI 返回格式非字典，跳过 [{path.name}]")
                continue

            if not post.get("categories") and ai_metadata.get("categories"):
                cat = ai_metadata["categories"]
                post["categories"] = cat[0] if isinstance(cat, list) else cat
            if not post.get("tags") and ai_metadata.get("tags"):
                tags = ai_metadata["tags"]
                post["tags"] = tags if isinstance(tags, list) else [tags]
            if not post.get("excerpt") and ai_metadata.get("excerpt"):
                post["excerpt"] = str(ai_metadata["excerpt"]).strip()
            if "toc" not in post.metadata:
                post["toc"] = True

            with open(path, "w", encoding="utf-8") as f:
                f.write(frontmatter.dumps(post) + "\n")

            updated_titles.append(post.get("title", path.stem))
            print(f"✅ 已更新: {path.name}")
        except Exception as e:
            print(f"❌ 处理 [{path.name}] 失败: {e}")

    return updated_titles


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def stop_hexo_preview() -> None:
    global hexo_process
    if hexo_process and hexo_process.poll() is None:
        print("🛑 正在停止本地预览服务器...")
        try:
            parent = psutil.Process(hexo_process.pid)
            for child in parent.children(recursive=True):
                child.terminate()
            parent.terminate()
            hexo_process.wait(timeout=5)
        except Exception:
            try:
                hexo_process.kill()
            except Exception:
                pass
        hexo_process = None
        print("✅ 预览服务器已停止")


def start_hexo_preview(port: int, include_drafts: bool = False) -> bool:
    global hexo_process
    if is_port_in_use(port):
        print(f"⚠️ 端口 {port} 已被占用，请改用 --port <端口> 或先释放该端口。")
        return False

    print("🧹 清理旧缓存并生成预览...")
    subprocess.run(hexo_cmd("clean"), cwd=ROOT_DIR, check=True)
    gen_args = ["generate", "--draft"] if include_drafts else ["generate"]
    subprocess.run(hexo_cmd(*gen_args), cwd=ROOT_DIR, check=True)

    srv_args = ["server", "-p", str(port)]
    if include_drafts:
        srv_args.append("--draft")

    print(f"🚀 启动本地预览服务器: http://localhost:{port}")
    hexo_process = subprocess.Popen(
        hexo_cmd(*srv_args),
        cwd=ROOT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    for _ in range(30):
        if hexo_process.poll() is not None:
            out = hexo_process.stdout.read() if hexo_process.stdout else ""
            print(f"❌ 预览服务器异常退出:\n{out}")
            return False
        if is_port_in_use(port):
            print(f"✅ 预览已就绪: http://localhost:{port}")
            return True
        time.sleep(0.5)

    print("❌ 等待预览端口就绪超时")
    stop_hexo_preview()
    return False


def open_in_browser(url: str) -> None:
    opener = "open" if platform.system() == "Darwin" else "xdg-open"
    if shutil.which(opener):
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def git_push(commit_msg: str) -> bool:
    try:
        subprocess.run(["git", "add", "."], cwd=ROOT_DIR, check=True)
        diff_check = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT_DIR)
        if diff_check.returncode == 0:
            print("ℹ️ 暂存区无改动，无需提交。")
            return True
        subprocess.run(["git", "commit", "-m", commit_msg], cwd=ROOT_DIR, check=True)
        print("⬆️ 正在推送至 origin/source（将自动触发 GitHub Actions 部署）...")
        subprocess.run(["git", "push", "origin", "source"], cwd=ROOT_DIR, check=True)
        print("🎉 推送成功！请稍候 1-2 分钟在 GitHub Actions 查看构建结果。")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Git 提交或推送失败 (exit={e.returncode})，请检查本地 Git 凭据/SSH 配置。")
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Hexo 博客 AI 辅助发布脚本（Mac/Linux）")
    parser.add_argument(
        "--api",
        choices=["deepseek", "gemini"],
        default="deepseek",
        help="选择 AI API（默认: deepseek）",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=HEXO_PORT,
        help=f"本地预览端口（默认: {HEXO_PORT}）",
    )
    parser.add_argument("--draft", action="store_true", help="本地预览时包含 source/_drafts 草稿")
    parser.add_argument("--preview-only", action="store_true", help="仅启动本地预览（不调用 AI、不提交推送）")
    parser.add_argument("--auto-push", action="store_true", help="跳过预览与确认，直接提交并推送")
    parser.add_argument("--no-preview", action="store_true", help="跳过预览，直接询问是否推送")
    parser.add_argument("--skip-ai", action="store_true", help="跳过 AI 补全与提交信息生成")
    parser.add_argument("-m", "--message", help="手动指定 Git Commit 消息（不调用 AI）")
    args = parser.parse_args()

    def _handle_sig(_signum, _frame):
        stop_hexo_preview()
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    os.chdir(ROOT_DIR)

    if args.preview_only:
        preview_url = f"http://localhost:{args.port}"
        if start_hexo_preview(args.port, include_drafts=args.draft):
            print(f"💡 按 Ctrl+C 停止预览，或直接访问 {preview_url}")
            try:
                while hexo_process and hexo_process.poll() is None:
                    time.sleep(1)
            finally:
                stop_hexo_preview()
        return

    changed_posts: list[str] = []
    if not args.skip_ai:
        init_client(args.api)
        changed_posts = process_posts()

    status = subprocess.check_output(["git", "status", "--short"], cwd=ROOT_DIR, text=True).strip()
    if not changed_posts and not status:
        print("没有检测到任何文件变动。")
        return

    if args.message:
        commit_msg = args.message
    elif args.skip_ai:
        commit_msg = "docs: update blog"
    elif changed_posts:
        print(f"📝 检测到元数据补全文章: {changed_posts}")
        commit_msg = get_ai_commit_message(f"Updated posts: {', '.join(changed_posts)}\n\n{status}")
    else:
        print("📝 检测到仓库文件变动...")
        commit_msg = get_ai_commit_message(status)

    print(f"💬 提交消息: {commit_msg}")

    if args.auto_push:
        git_push(commit_msg)
        return

    if args.no_preview:
        choice = input("是否立即提交并推送发布? (y/n): ").strip().lower()
        if choice == "y":
            git_push(commit_msg)
        return

    preview_url = f"http://localhost:{args.port}"
    print("\n" + "=" * 50)
    print(f"📖 本地预览模式 ({preview_url})")
    print("=" * 50)

    if not start_hexo_preview(args.port, include_drafts=args.draft):
        choice = input("预览启动失败，是否仍直接提交推送? (y/n): ").strip().lower()
        if choice == "y":
            git_push(commit_msg)
        return

    try:
        while True:
            choice = (
                input("\n操作 [o:浏览器打开, p:推送发布, r:重新生成, s:停止退出]: ")
                .strip()
                .lower()
            )
            if choice == "o":
                open_in_browser(preview_url)
            elif choice == "p":
                stop_hexo_preview()
                git_push(commit_msg)
                break
            elif choice == "r":
                stop_hexo_preview()
                if not start_hexo_preview(args.port, include_drafts=args.draft):
                    break
            elif choice == "s":
                stop_hexo_preview()
                print("👋 已退出预览")
                break
            else:
                print("请输入 o / p / r / s")
    finally:
        stop_hexo_preview()


if __name__ == "__main__":
    main()
