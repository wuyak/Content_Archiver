# -*- coding: utf-8 -*-
"""
Zhihu Archiver - Main Script

Usage:
    python run.py                    # Read URL from config.yaml
    python run.py <url>              # Specify Zhihu answer/article URL via command line
"""

import sys
import os
import asyncio

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(line_buffering=True)

try:
    import yaml
except ImportError:
    from console import console_print

    console_print("[!] Required: pip install pyyaml")
    sys.exit(1)

from console import console_print
from services.archive_service import run_archive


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
    console_print("=" * 50)
    console_print("  URL not configured")
    console_print("=" * 50)
    url = input("\nEnter Zhihu answer/article URL: ").strip()
    if not url:
        console_print("[!] No URL provided")
        sys.exit(1)
    return url

async def main():
    url = get_url()
    config = load_config()

    output_base = config.get("output_dir", "./output")
    mode = config.get("mode", "all")
    order = config.get("order", "both")

    console_print("=" * 50)
    console_print(f"  URL: {url[:50]}...")
    console_print(f"  Mode: {mode} | Order: {order}")
    console_print(f"  Output: {output_base}/")
    console_print("=" * 50)

    result = await run_archive(
        url=url,
        mode=mode,
        order=order,
        output_dir=output_base,
        include_images=config.get("include_images", True),
        headless=config.get("headless", False),
        return_mode="summary",
    )

    if not result.get("ok"):
        console_print("[X] 运行失败")
        for error in result.get("errors", []):
            console_print(f"  - {error}")
        sys.exit(1)

    console_print(f"Output: {result.get('folder_name', '')}/")
    for file_path in result.get("files", []):
        console_print(f"[OK] Generated: {os.path.basename(file_path)}")
    console_print("=" * 50)
    console_print("  Done!")
    console_print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
