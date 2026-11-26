import yaml
import os

FILE_PATH = "/Users/duguke/Desktop/Optimal_Core.yaml"

def main():
    if not os.path.exists(FILE_PATH):
        print(f"❌ 找不到文件: {FILE_PATH}")
        return

    with open(FILE_PATH, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # 定义同花顺直连规则
    ths_rules = [
        'DOMAIN-KEYWORD,ths,DIRECT',
        'DOMAIN-SUFFIX,ths.cn,DIRECT',
        'DOMAIN-KEYWORD,tonghuashun,DIRECT',
    ]

    # 获取现有规则
    current_rules = config.get('rules', [])
    
    # 过滤掉已存在的同花顺规则，避免重复
    filtered_rules = [r for r in current_rules if not any(kw in r for kw in ['ths', 'tonghuashun'])]
    
    # 将直连规则放在最顶端 (最高优先级)
    config['rules'] = ths_rules + filtered_rules

    with open(FILE_PATH, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, allow_unicode=True, sort_keys=False, default_flow_style=False)
    
    print("✅ 同花顺直连规则已注入配置顶端")

if __name__ == "__main__":
    main()
