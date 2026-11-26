#!/bin/zsh

# 配置
CONFIG_FILE="/Users/duguke/.config/clash/core_nodes_full.yaml"
DB_FILE="/Users/duguke/Library/Application Support/com.follow.clash/database.sqlite"
PORT=8082
LOG_FILE="/tmp/core_guard.log"

echo "[$(date)] Core Guard Starting..." > $LOG_FILE

# 强制修改数据库 URL
update_db() {
    echo "[$(date)] Updating FlClash database URLs to localhost:$PORT..." >> $LOG_FILE
    sqlite3 "$DB_FILE" "UPDATE profiles SET url='http://127.0.0.1:$PORT/config.yaml' WHERE url IS NOT NULL;"
}

# 启动伪装服务器
start_server() {
    echo "[$(date)] Starting Fake Subscription Server on port $PORT..." >> $LOG_FILE
    # 使用 python -m http.server 极简方案，通过 symlink 将 config.yaml 映射到根目录
    mkdir -p /tmp/clash_fake
    ln -sf "$CONFIG_FILE" /tmp/clash_fake/config.yaml
    cd /tmp/clash_fake && nohup python3 -m http.server $PORT > /dev/null 2>&1 &
    echo $! > /tmp/clash_server.pid
}

# 主守护循环
while true; do
    # 1. 检查进程
    if ! pgrep -f "http.server $PORT" > /dev/null; then
        echo "[$(date)] Server crashed! Restarting..." >> $LOG_FILE
        start_server
    fi
    
    # 2. 定时强制刷新数据库 (防止被 GUI 改回去)
    update_db
    
    sleep 10
done
