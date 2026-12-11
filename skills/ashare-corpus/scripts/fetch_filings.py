"""个股公告(巨潮资讯，经 AKShare)：增量抓取自选股公告标题/链接/类型标签。
用法: python fetch_filings.py [--days 30]"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse, time, random, datetime as dt
from common import *

TAGS = {"业绩": ["年度报告", "半年度报告", "季度报告", "业绩预告", "业绩快报"],
        "资本运作": ["回购", "增持", "减持", "定增", "可转债", "重组", "收购", "股权激励"],
        "风险": ["问询函", "关注函", "立案", "处罚", "诉讼", "退市", "风险提示", "ST"],
        "经营": ["中标", "合同", "投资", "产能", "分红", "利润分配", "董事会", "股东大会"]}


def tag(title):
    return [k for k, ws in TAGS.items() if any(w in title for w in ws)]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    if not is_trade_day():
        print("非交易日，仍抓取公告(公告可在非交易日发布)")
    import akshare as ak
    con, st, n = db(), load_state(), 0
    end = dt.date.today()
    for w in watchlist():
        last = st.get("filings", {}).get(w["code"])
        start = (dt.date.fromisoformat(last) - dt.timedelta(days=1)) if last else end - dt.timedelta(days=a.days)
        try:
            df = ak.stock_zh_a_disclosure_report_cninfo(symbol=w["code"], market="沪深京", category="",
                                                        start_date=start.strftime("%Y%m%d"),
                                                        end_date=end.strftime("%Y%m%d"))
        except Exception as e:
            print(w["code"], "失败:", e); continue
        newest = last or ""
        for r in df.itertuples(index=False):
            title, t, url = str(r[2]), str(r[3])[:19], str(r[4])
            body = f"# {title}\n\n- 公司: {w['name']}({w['code']})\n- 披露时间: {t}\n- 类型标签: {', '.join(tag(title)) or '未分类'}\n- 原文: {url}\n"
            save_doc(con, f"filing:{sha(url)}", "filing", f"{w['name']} {title}", body, ticker=w["code"],
                     published_at=t, as_of=t, source="巨潮资讯", source_level="official", url=url)
            newest = max(newest, t[:10]); n += 1
        if newest: st.setdefault("filings", {})[w["code"]] = newest
        time.sleep(random.uniform(0.5, 1.2))
    con.commit(); save_state(st); print(f"公告入库 {n} 条")


if __name__ == "__main__":
    main()
