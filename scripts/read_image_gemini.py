#!/usr/bin/env python3
"""Gemini 读图工具 — 绕过 OpenClaw 内置 read 链路的转码 bug。

用法:
  python3 scripts/read_image_gemini.py <图片路径> [提示词]

依赖: ~/.openclaw/credentials/google-default.json (google API key)
注意: 当前机场节点落地均在 Gemini 不支持区（US/ZA/TRS），此工具在
      机场提供真实美/日/新/台原生落地节点前不可用。工具本身已验证可用
      （2026-11-16 05:46 直连成功读出 DevTools 截屏）。
"""
import json
import sys
import base64
import urllib.request
import urllib.error
from pathlib import Path

KEY_FILE = Path.home() / '.openclaw' / 'credentials' / 'google-default.json'
API = 'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent'


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    img = Path(sys.argv[1]).expanduser()
    prompt = sys.argv[2] if len(sys.argv) > 2 else "描述这张图片的内容：页面、文字、报错、状态。"
    if not img.exists():
        print(f"图片不存在: {img}")
        sys.exit(1)

    key = json.loads(KEY_FILE.read_text())['apiKey']
    b64 = base64.b64encode(img.read_bytes()).decode()
    body = json.dumps({
        "contents": [{"parts": [
            {"text": prompt},
            {"inline_data": {"mime_type": "image/png", "data": b64}},
        ]}],
    }).encode()

    req = urllib.request.Request(
        f"{API}?key={key}",
        data=body,
        headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            resp = json.loads(r.read().decode())
            print(resp['candidates'][0]['content']['parts'][0].get('text', ''))
    except urllib.error.HTTPError as e:
        err = e.read().decode()[:300]
        if 'location is not supported' in err:
            print("❌ 出口节点在 Gemini 不支持区（US/ZA/TRS 等）。")
            print("   需要真实落地的美/日/新/台原生IP节点（当前机场全为假标签中转）。")
            print("   节点修复后重跑本脚本即可。")
        else:
            print(f"HTTP {e.code}: {err}")
    except Exception as e:
        print(f"FAIL: {type(e).__name__}: {str(e)[:150]}")


if __name__ == '__main__':
    main()
