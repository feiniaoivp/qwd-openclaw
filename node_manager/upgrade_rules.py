import yaml
import os

INPUT_FILE = "/Users/duguke/Desktop/Optimal_Core.yaml"
OUTPUT_FILE = "/Users/duguke/Desktop/Optimal_Core_Pro.yaml"

def main():
    if not os.path.exists(INPUT_FILE):
        print("❌ 找不到输入文件")
        return

    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # --- 1. 增强 DNS 配置 (根治 Rule 模式失效) ---
    config['dns'] = {
        'enable': True,
        'ipv6': False,
        'enhanced-mode': 'fake-ip',
        'fake-ip-range': '198.18.0.1/16',
        'nameserver': [
            '223.5.5.5',
            '119.29.29.29'
        ],
        'fallback': [
            '8.8.8.8',
            '1.1.1.1'
        ],
        'fallback-filter': {
            'geoip': ['cn'],
            'geoip-code': ['CN'],
            'geosite': ['cn']
        }
    }

    # --- 2. 优化策略组 (增加 AI 专用通道和兜底) ---
    # 保留原有的 proxies 列表
    proxies = config.get('proxies', [])
    
    # 这里的策略组设计：
    # Core_Best: 自动测速最快
    # AI_Channel: 专门用于 AI (强制选美国节点)
    # Core_Select: 手动选择
    
    # 筛选美国节点用于 AI 通道
    us_nodes = [p['name'] for p in proxies if '美国' in p['name'] or 'USA' in p['name']]
    if not us_nodes: us_nodes = [p['name'] for p in proxies[:5]] # 兜底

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
            'url': 'https://domain.google.com/generate_204',
            'interval': 300
        },
        {
            'name': '🎯 Core_Select',
            'type': 'select',
            'proxies': ['🚀 Core_Best', '🤖 AI_Channel'] + [p['name'] for p in proxies]
        }
    ]

    # --- 3. 落地智能分流规则 (Rule Mode) ---
    # 优先级：AI -> 国内直连 -> 拦截 $\rightarrow$ 其余走 Core_Best
    config['rules'] = [
        # AI 专用
        'DOMAIN-KEYWORD,openai,🤖 AI_Channel',
        'DOMAIN-KEYWORD,chatgpt,🤖 AI_Channel',
        'DOMAIN-KEYWORD,claude,🤖 AI_Channel',
        'DOMAIN-KEYWORD,google,🤖 AI_Channel',
        'DOMAIN-KEYWORD,gemini,🤖 AI_Channel',
        'DOMAIN-SUFFIX,anthropic.com,🤖 AI_Channel',
        'DOMAIN-SUFFIX,openai.com,🤖 AI_Channel',
        
        # 国内直连 (精简核心规则)
        'GEOIP,CN,DIRECT',
        'GEOSITE,CN,DIRECT',
        'DOMAIN-KEYWORD,baidu,DIRECT',
        'DOMAIN-KEYWORD,taobao,DIRECT',
        'DOMAIN-KEYWORD,alipay,DIRECT',
        'DOMAIN-KEYWORD,tencent,DIRECT',
        
        # 拦截垃圾流量
        'DOMAIN-KEYWORD,adserver,REJECT',
        'DOMAIN-KEYWORD,analytics,REJECT',
        
        # 兜底：其余全部走最优通道
        'MATCH,🚀 Core_Best'
    ]

    # 写入文件
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, allow_unicode=True, sort_keys=False)
    
    print(f"✅ 升级版配置已生成: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
