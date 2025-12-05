# -*- coding: utf-8 -*-
"""
Zhihu Archiver - Main Script

Usage:
    python run.py                    # Read URL from config.yaml
    python run.py <url>              # Specify URL via command line
"""

import sys
import os
import asyncio
import time
import re

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(line_buffering=True)

try:
    import yaml
except ImportError:
    print("[!] Required: pip install pyyaml")
    sys.exit(1)

from browser import BrowserManager
from login import ensure_login
from answer import fetch_answer, process_answer
from comment import fetch_comments, generate_markdown


def load_config(path: str = "config.yaml") -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_url() -> str:
    """Get URL: command line > config.yaml > user input"""
    # 1. Command line argument
    if len(sys.argv) > 1:
        return sys.argv[1]

    # 2. config.yaml
    config = load_config()
    if config.get("url"):
        return config["url"]

    # 3. User input
    print("=" * 50)
    print("  URL not configured")
    print("=" * 50)
    url = input("\nEnter Zhihu answer URL: ").strip()
    if not url:
        print("[!] No URL provided")
        sys.exit(1)
    return url


def sanitize_filename(name: str, max_len: int = 50) -> str:
    name = re.sub(r'[<>:"/\|?*]', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    if len(name) > max_len:
        name = name[:max_len].rstrip()
    return name or "untitled"


async def download_images(browser, image_urls: list, images_dir: str) -> int:
    if not image_urls:
        return 0

    os.makedirs(images_dir, exist_ok=True)
    success = 0

    for img_url, filename in image_urls:
        try:
            response = await browser.page.request.get(img_url)
            if response.ok:
                img_data = await response.body()
                with open(os.path.join(images_dir, filename), "wb") as f:
                    f.write(img_data)
                success += 1
            else:
                print(f"  [!] Image failed: {filename}")
        except Exception as e:
            print(f"  [!] Image error: {filename} ({e})")

    return success


async def main():
    url = get_url()
    config = load_config()

    output_base = config.get("output_dir", "./output")
    mode = config.get("mode", "all")
    order = config.get("order", "both")

    print("=" * 50)
    print(f"  URL: {url[:50]}...")
    print(f"  Mode: {mode} | Order: {order}")
    print(f"  Output: {output_base}/")
    print("=" * 50)

    async with BrowserManager(headless=False) as browser:
        await ensure_login(browser.page, url)

        t0 = time.time()
        data = await fetch_answer(browser.page, url)

        author = sanitize_filename(data.get("author", "anonymous"), max_len=20)
        title = sanitize_filename(data.get("title", "untitled"), max_len=40)
        folder_name = f"{author}_{title}"
        output_dir = os.path.join(output_base, folder_name)
        os.makedirs(output_dir, exist_ok=True)

        print(f"Output: {folder_name}/")

        if mode in ("answer", "all"):
            result = process_answer(data, url)

            if result.images:
                images_dir = os.path.join(output_dir, "images")
                img_count = await download_images(browser, result.images, images_dir)
                print(f"[OK] Images: {img_count}/{len(result.images)}")

            with open(os.path.join(output_dir, "answer.md"), "w", encoding="utf-8") as f:
                f.write(result.markdown)
            print(f"[OK] Answer: answer.md ({time.time()-t0:.1f}s)")

        if mode in ("comments", "all"):
            default_comments, latest_comments, stats = await fetch_comments(browser, url)

            if order in ("both", "default"):
                with open(os.path.join(output_dir, "default_comment.md"), "w", encoding="utf-8") as f:
                    f.write(generate_markdown(default_comments, url))
                print(f"[OK] Comments (default): default_comment.md")

            if order in ("both", "latest"):
                with open(os.path.join(output_dir, "latest_comment.md"), "w", encoding="utf-8") as f:
                    f.write(generate_markdown(latest_comments, url))
                print(f"[OK] Comments (latest): latest_comment.md")

    print("=" * 50)
    print("  Done!")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
