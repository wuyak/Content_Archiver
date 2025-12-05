# Zhihu Answer Archiver

Export Zhihu answers and comments to structured Markdown.

## Features

- **Login once, use persistently** - Login state saved locally
- **Full content export** - Text, metadata, images
- **Hierarchical comments** - Preserves parent-child relationships
- **Dual-sort optimization** - Outputs both "default" and "latest" sorting, fetches child comments only once

## Install

```bash
pip install playwright playwright-stealth pyyaml beautifulsoup4 lxml
playwright install chromium
```

## Usage

```bash
# 1. Login (browser opens, scan QR or enter password)
python login.py

# 2. Edit config.yaml (set target URL)

# 3. Run
python run.py
```

## Config (config.yaml)

```yaml
url: https://www.zhihu.com/question/xxx/answer/yyy
output_dir: ./output
mode: all           # answer | comments | all
```

## Output

```
output/
└── Author_Title/
    ├── answer.md
    ├── default_comment.md
    ├── latest_comment.md
    └── images/
```

## Disclaimer

**For personal study and research only.**

- No commercial use
- No bulk collection
- Users bear all legal responsibility
- Author assumes no liability for misuse
