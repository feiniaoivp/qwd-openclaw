#!/usr/bin/env python3
"""研报正文回写：抓取东财研报详情页 #ctx-content 正文，回填 content/summary_text 并重解析字段。

用法: python3 analysis/research_report_enrich.py [YYYY-MM-DD]
默认今天。对 data/research/{date}_*.json 中每条带 url 的研报执行。
"""
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from research_report_extractor import parse_report_content  # noqa: E402

DATA_DIR = Path(__file__).parent.parent / "data" / "research"
HEADERS = {
    "Referer": "https://data.eastmoney.com/",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
}


def fetch_body(url: str, timeout: int = 12) -> str:
    """抓取详情页正文 (#ctx-content)。失败返回空串。"""
    m = re.search(r"info/([A-Z0-9]+)\.html", url or "")
    if not m:
        return ""
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        html = r.text
    except Exception:
        return ""
    i = html.find('id="ctx-content"')
    if i < 0:
        i = html.find("ctx-content")
    if i < 0:
        return ""
    # 跳过开标签本身，从其后的 '>' 之后开始
    gt = html.find(">", i)
    if gt > 0:
        i = gt + 1
    end = html.find("</div>", html.find("</p>", i) if html.find("</p>", i) > 0 else i)
    # 正文常含大量 <p>，取到内容区结束标记（页面尾部 nav 前截断即可）
    chunk = html[i:i + 200000]
    # 截掉脚本/样式
    chunk = re.sub(r"<(script|style)[\s\S]*?</\1>", "", chunk)
    # 去标签
    text = re.sub(r"<[^>]+>", "\n", chunk)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    lines = [ln.strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]
    body = "\n".join(lines)
    # 去掉正文尾部页面导航/声明残留（"今日最新研究报告"为所有页面通用尾部边界）
    for marker in ["今日最新研究报告", "郑重声明：", "郑重声明:", "免责声明", "版权所有：东方财富",
                   "版权所有:东方财富", "扫一扫下载APP", "相关阅读", "热点推荐"]:
        j = body.find(marker)
        if j > 200:
            body = body[:j]
            break
    return body.strip()


def enrich_file(path: Path) -> tuple[int, int]:
    try:
        reports = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return (0, 0)
    ok = fail = 0
    changed = False
    for rep in reports:
        # 已富集但含页面残渣的旧条目：重清洗
        c = rep.get("content", "")
        dirty = (c.startswith('id="ctx-content"') or "郑重声明" in c or "扫一扫下载APP" in c
                 or "版权所有" in c[-300:] or "意见与建议" in c[-300:])
        if rep.get("summary_text") and not dirty:
            ok += 1
            continue
        rep["summary_text"] = ""
        url = rep.get("url") or ""
        if "data.eastmoney.com/report/info/" not in url:
            fail += 1
            continue
        body = fetch_body(url)
        if not body or len(body) < 80:
            fail += 1
            time.sleep(0.3)
            continue
        rep["content"] = body
        rep["summary_text"] = body[:1000]
        parsed = parse_report_content(body)
        rep["target_price"] = parsed["target_price"] if parsed["target_price"] is not None else rep.get("target_price")
        if parsed["rating"]:
            rep["rating"] = parsed["rating"]
        rep["viewpoints"] = parsed["viewpoints"]
        rep["catalysts"] = parsed["catalysts"]
        rep["risks"] = parsed["risks"]
        rep["raw_excerpt"] = body[:500]
        ok += 1
        changed = True
        time.sleep(0.3)
    if not changed:
        changed = clean_existing(reports)
    if changed:
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(reports, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    return (ok, fail)


def clean_existing(reports: list) -> bool:
    """对已存储但含尾部残渣的正文做纯本地截断，不重新抓取。返回是否有变化。"""
    changed = False
    for rep in reports:
        c = rep.get("content", "")
        j = c.find("今日最新研究报告")
        if j > 200:
            new = c[:j].strip()
            rep["content"] = new
            rep["summary_text"] = new[:1000]
            rep["raw_excerpt"] = new[:500]
            changed = True
    return changed


def main() -> None:
    date = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y-%m-%d")
    files = sorted(DATA_DIR.glob(f"{date}_*.json"))
    total_ok = total_fail = 0
    for f in files:
        if f.name.endswith(".bak"):
            continue
        ok, fail = enrich_file(f)
        total_ok += ok
        total_fail += fail
        print(f"INFO {f.name}: enriched/kept {ok}, failed {fail}")
    print(f"DONE date={date} ok={total_ok} fail={total_fail}")

if __name__ == "__main__":
    main()
