import os, socket, yaml, time
from collections import defaultdict

PROFILES_DIR = "/Users/duguke/Library/Application Support/com.follow.clash/profiles/"
OUTPUT_FILE = "/Users/duguke/Desktop/Optimal_Core.yaml"

def probe_node(node):
    server = node.get('server')
    port = node.get('port')
    if not server or not port: return False
    
    try:
        # L1: TCP Handshake
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.5)
        s.connect((server, int(port)))
        
        # L2: Protocol Response (Simple probe)
        # 发送 8 字节空包，真正的 SS/VMess 服务器通常不会直接 Reset
        s.sendall(b'\x00' * 8)
        res = s.recv(1024)
        s.close()
        
        # 如果有响应且不为 0，认为协议层活跃
        return len(res) > 0
    except:
        return False

def main():
    all_nodes = []
    seen = set()
    
    print("🔍 正在扫描配置文件...")
    for filename in os.listdir(PROFILES_DIR):
        if filename.endswith('.yaml'):
            path = os.path.join(PROFILES_DIR, filename)
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    if not data or 'proxies' not in data: continue
                    for p in data['proxies']:
                        # 唯一标识：server+port+cipher+password
                        node_id = f"{p.get('server')}:{p.get('port')}:{p.get('cipher')}:{p.get('password')}"
                        if node_id not in seen:
                            all_nodes.append(p)
                            seen.add(node_id)
            except: continue

    print(f"📦 发现 {len(all_nodes)} 个唯一节点。开始深度探测 (L1+L2)...")
    
    alive_nodes = []
    for i, node in enumerate(all_nodes):
        name = node.get('name', f"node_{i}")
        if probe_node(node):
            print(f"  ✅ {name} [PASS]")
            alive_nodes.append(node)
        else:
            # 静默过滤，避免日志刷屏
            pass

    print(f"\n✨ 扫描完成！存活节点: {len(alive_nodes)} / 总数 {len(all_nodes)}")

    # 构建精简配置
    final_config = {
        'mixed-port': 7890,
        'allow-lan': True,
        'mode': 'rule',
        'log-level': 'info',
        'proxies': alive_nodes,
        'proxy-groups': [
            {'name': 'Core_Best', 'type': 'url-test', 'proxies': [n['name'] for n in alive_nodes], 'url': 'http://www.gstatic.com/generate_204', 'interval': 300},
            {'name': 'Core_Select', 'type': 'select', 'proxies': ['Core_Best'] + [n['name'] for n in alive_nodes]}
        ],
        'rules': ['MATCH,GLOBAL']
    }

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        yaml.dump(final_config, f, allow_unicode=True, sort_keys=False)
    
    print(f"\n💾 已生成最优配置: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
