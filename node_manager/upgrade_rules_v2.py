import yaml
import os

INPUT_FILE = "/Users/duguke/Desktop/Optimal_Core.yaml"
OUTPUT_FILE = "/Users/duguke/Desktop/Optimal_Core_Pro_v2.yaml"

def main():
    if not os.path.exists(INPUT_FILE):
        print("❌ 找不到输入文件")
        return

    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # --- 1. 极致兼容的 DNS 配置 ---
    # 确保 nameserver 和 fallback 是标准的字符串列表
    config['dns'] = {
        'enable': True,
        'ipv6': False,
        'enhanced-mode': 'fake-ip',
        'fake-ip-range': '198.18.0.1/16',
        'nameserver': ['223.5.5.5', '119.29.29.29'],
        'fallback': ['8.8.8.8', '1.1.1.1'],
        'fallback-filter': {
            'geoip': ['cn'],
            'geoip-code': ['CN'],
            'geosite': ['cn']
        }
    }

    # --- 2. 策略组修正 ---
    proxies = config.get('proxies', [])
    us_nodes = [p['name'] for p in proxies if '美国' in p['name'] or 'USA' in p['name']]
    if not us_nodes: us_nodes = [p['name'] for p in proxies[:5]]

    config['proxy-groups'] = [
        {
            'name': '🚀 Core_Best',
            'type': 'url-test',
            'proxies': [p['name'] for p in proxies],
            'url': 'http://www.gstatic.com/generate_204',
            'interval': 300
        },
        {
            'name': '🤖 AI_Channel',
            'type': 'url-test',
            'proxies': us_nodes,
            'url': 'http://www.gstatic.com/generate_204',
            'interval': 300
        },
        {
            'name': '🎯 Core_Select',
            'type': 'select',
            'proxies': ['🚀 Core_Best', '🤖 AI_Channel'] + [p['name'] for p in proxies]
        }
    ]

    # --- 3. 严格格式的规则集 ---
    # 确保每一条规则都是严格的 "类型,值,策略" 字符串格式
    config['rules'] = [
        'DOMAIN-KEYWORD,openai,🤖 AI_Channel',
        'DOMAIN-KEYWORD,chatgpt,🤖 AI_Channel',
        'DOMAIN-KEYWORD,claude,🤖 AI_Channel',
        'DOMAIN-KEYWORD,google,🤖 AI_Channel',
        'DOMAIN-KEYWORD,gemini,🤖 AI_Channel',
        'DOMAIN-SUFFIX,anthropic.com,🤖 AI_Channel',
        'DOMAIN-SUFFIX,openai.com,🤖 AI_Channel',
        'GEOIP,CN,DIRECT',
        'GEOSITE,CN,DIRECT',
        'DOMAIN-KEYWORD,baidu,DIRECT',
        'DOMAIN-KEYWORD,taobao,DIRECT',
        'DOMAIN-KEYWORD,alipay,DIRECT',
        'DOMAIN-KEYWORD,tencent,DIRECT',
        'DOMAIN-KEYWORD,adserver,REJECT',
        'DOMAIN-KEYWORD,analytics,REJECT',
        'MATCH,🚀 Core_Best'
    ]

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        # 使用 default_flow_style=False 强制生成标准的 YAML 块格式，避免内联 [ ] 导致解析错误
        yaml.dump(config, f, allow_unicode=True, sort_keys=False, default_flow_style=False)
    
    print(f"✅ 修正版配置已生成: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
