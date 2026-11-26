import os, socket, yaml, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict

PROFILES_DIR = "/Users/duguke/Library/Application Support/com.follow.clash/profiles/"
OUTPUT_FILE = "/Users/duguke/Desktop/Optimal_Core.yaml"
TMP_ALIVE = "/tmp/nodes_alive.txt"

def probe_node(node):
    server = node.get('server')
    port = node.get('port')
    if not server or not port: return None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.connect((server, int(port)))
        s.sendall(b'\x00' * 8)
        res = s.recv(1024)
        s.close()
        if len(res) > 0:
            return node
    except:
        pass
    return None

def main():
    all_nodes = []
    seen = set()
    for filename in os.listdir(PROFILES_DIR):
        if filename.endswith('.yaml'):
            try:
                with open(os.path.join(PROFILES_DIR, filename), 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    if not data or 'proxies' not in data: continue
                    for p in data['proxies']:
                        node_id = f"{p.get('server')}:{p.get('port')}:{p.get('cipher')}:{p.get('password')}"
                        if node_id not in seen:
                            all_nodes.append(p)
                            seen.add(node_id)
            except: continue

    print(f"📦 待探测节点: {len(all_nodes)}")
    
    alive_nodes = []
    # 使用线程池并发探测
    with ThreadPoolExecutor(max_workers=20) as executor:
        future_to_node = {executor.submit(probe_node, n): n for n in all_nodes}
        for future in as_completed(future_to_node):
            res = future.result()
            if res:
                alive_nodes.append(res)
                # 实时记录
                with open(TMP_ALIVE, 'a', encoding='utf-8') as f:
                    f.write(str(res) + "\n")
                print(f"  ✅ 发现可用节点: {res.get('name')}")

    print(f"\n✨ 扫描完成！存活: {len(alive_nodes)}")

    if not alive_nodes:
        print("❌ 未发现存活节点。")
        return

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
    print(f"💾 已生成: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
