"""初始化：建目录/数据库、生成 watchlist 模板、把 references/*.md 作为 knowledge 入库。"""
from pathlib import Path
from common import *

con = db()
if not WATCHLIST.exists():
    # SSOT：自选股默认由 analysis.fib_extension_scan.WATCHLIST 派生（本仓关注池唯一事实来源）
    try:
        from analysis.fib_extension_scan import WATCHLIST as _WL
        lines = ["# 代码 名称 行业   (默认由 WATCHLIST 派生，agent 可在此追加关注标的)"] + \
                [f"{code} {name}" for code, name in _WL.items()]
    except Exception:
        lines = ["# 代码 名称 行业   (agent 可在此追加关注标的)",
                 "600519 贵州茅台 白酒", "000001 平安银行 银行", "300750 宁德时代 新能源"]
    WATCHLIST.write_text("\n".join(lines) + "\n", encoding="utf-8")
ref = Path(__file__).resolve().parent.parent / "references"
for f in ref.glob("*.md"):
    save_doc(con, f"knowledge:{f.stem}", "knowledge", f.stem, f.read_text(encoding="utf-8"),
             source="本地手册", source_level="reference")
con.commit()
print("OK, corpus dir =", ROOT)
