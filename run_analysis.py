import akshare as ak
import pandas as pd
import traceback
import sys
import os

# Add the skills directory to path so we can import multi_dimension_strategy
skills_path = "/Users/duguke/.openclaw/workspace/skills"
if skills_path not in sys.path:
    sys.path.insert(0, skills_path)

# Import the strategy function
try:
    from multi_dimension_strategy import run_multi_dimension_strategy
except ImportError as e:
    print(f"错误: 无法导入 multi_dimension_strategy: {e}")
    sys.exit(1)

# Stock list: (code, name) —— SSOT 派生（2026-12-18）
# 唯一事实来源 = analysis/fib_extension_scan.py 的 WATCHLIST。
# 禁止内嵌硬编码股票列表（原内嵌 26 只，含池外票 300827/601865，且漏 11 只池内票）。
from analysis.fib_extension_scan import WATCHLIST
stocks = [(code, name) for code, name in WATCHLIST.items()]

# Ensure output directory exists
output_dir = "/Users/duguke/.openclaw/workspace"

# 2026-12-18 族群修复：本脚本原先无参数解析，`--help` 被忽略 → 真跑 akshare
# 拉数并写 output CSV。探参数造成真实副作用，必须在任何副作用之前早返回。
if "--help" in sys.argv or "-h" in sys.argv:
    print("用法: python3 run_analysis.py")
    print("  无参数 = 对内嵌股票列表跑多维度策略分析（写 output CSV，会联网）")
    print("  --help = 打印本说明后退出，不联网、不写盘")
    sys.exit(0)

os.makedirs(output_dir, exist_ok=True)

success_count = 0
fail_count = 0

for code, name in stocks:
    print(f"\n=== 处理股票: {code} {name} ===")
    try:
        # 1. 读取已下载的CSV数据
        # 路径 SSOT（2026-12-18）：不再硬编码，走 analysis.data_paths 两湖查找
        from analysis.data_paths import find_stock_csv
        input_path = find_stock_csv(code)
        if not input_path:
            print(f"  ✗ 找不到 {code} 的CSV数据")
            fail_count += 1
            continue
        
        # 读取CSV文件，第一列是空的（索引列），我们将其作为索引读取
        df = pd.read_csv(input_path, index_col=0)
        
        print(f"  ✓ 成功读取数据，共 {len(df)} 条记录")
        print(f"  列名: {list(df.columns)}")
        
        # 确保日期列存在并转换为datetime
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'])
        else:
            # 如果没有日期列，创建一个日期索引（虽然我们的CSV有日期列）
            df['date'] = pd.date_range(end=pd.Timestamp.today(), periods=len(df))
        
        # 按日期排序
        df = df.sort_values('date').reset_index(drop=True)
        
        # 2. 应用策略
        result_df = run_multi_dimension_strategy(df.copy())
        
        # 3. 添加股票信息
        result_df['股票代码'] = code
        result_df['股票名称'] = name
        
        # 4. 保存结果
        output_path = os.path.join(output_dir, f"analysis_result_{code}.csv")
        result_df.to_csv(output_path, index=False, encoding='utf_8_sig')
        print(f"  ✓ 结果已保存至: {output_path}")
        
        # 5. 信号统计
        signal_counts = result_df['Signal'].value_counts()
        buy_count = signal_counts.get(1, 0)
        sell_count = signal_counts.get(-1, 0)
        hold_count = signal_counts.get(0, 0)
        print(f"  信号统计: 买入(1)={buy_count}, 卖出(-1)={sell_count}, 观望(0)={hold_count}")
        
        success_count += 1
        
    except Exception as e:
        print(f"  ✗ 处理股票 {code} {name} 时出错: {e}")
        traceback.print_exc()
        fail_count += 1
        continue

# 7. 处理完所有股票后，打印总结
print("\n=== 处理完毕 ===")
print(f"成功分析的股票数量: {success_count}")
print(f"失败的股票数量: {fail_count}")