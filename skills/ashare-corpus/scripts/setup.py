"""初始化：建目录/数据库、生成 watchlist 模板、把 references/*.md 作为 knowledge 入库。"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from pathlib import Path
from common import *

con = db()
if not WATCHLIST.exists():
    WATCHLIST.write_text("# 代码 名称 行业   (agent 可在此追加关注标的)\n"
                         "600519 贵州茅台 白酒\n000001 平安银行 银行\n300750 宁德时代 新能源\n",
                         encoding="utf-8")
ref = Path(__file__).resolve().parent.parent / "references"
for f in ref.glob("*.md"):
    save_doc(con, f"knowledge:{f.stem}", "knowledge", f.stem, f.read_text(encoding="utf-8"),
             source="本地手册", source_level="reference")
con.commit()
print("OK, corpus dir =", ROOT)
