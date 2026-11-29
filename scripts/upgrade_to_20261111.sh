#!/bin/bash
# OpenClaw 2026.11.10 -> 2026.11.11 升级脚本（symlink 方案，不碰 plist）
# 执行前提：2026.11.11 已安装到 ~/.openclaw/versions/2026.11.11
set -euo pipefail

VER_DIR="$HOME/.openclaw/versions/2026.11.11"
PKG="$VER_DIR/node_modules/openclaw/package.json"

echo "=== [1/5] 校验目标版本已安装 ==="
if [ ! -f "$PKG" ]; then
  echo "❌ $PKG 不存在，请先跑 npm install" >&2
  exit 1
fi
VER=$(node -e "console.log(require('$PKG').version)")
echo "目标版本: $VER"
[ "$VER" = "2026.11.11" ] || { echo "❌ 版本号不符: $VER" >&2; exit 1; }

echo "=== [2/5] 切换 current symlink ==="
ln -sfn "$VER_DIR/node_modules/.bin" "$HOME/.openclaw/current"
ls -la "$HOME/.openclaw/current"

echo "=== [3/5] 更新 version.lock ==="
echo 'OPENCLAW_VERSION="2026.11.11"' > "$HOME/.openclaw/version.lock"
cat "$HOME/.openclaw/version.lock"

echo "=== [4/5] 受控重启网关（SIGUSR2，launchd 兜底）==="
# 用 openclaw gateway restart 走受控重启，不会杀 exec 会话
openclaw gateway restart 2>&1 || true

echo "=== [5/5] 等待网关恢复并验证版本 ==="
for i in $(seq 1 30); do
  sleep 2
  STATUS=$(openclaw gateway status 2>/dev/null | grep -oP 'Gateway version: \K[0-9.]+' || true)
  if [ "$STATUS" = "2026.11.11" ]; then
    echo "✅ 网关已升级到 $STATUS"
    openclaw gateway status 2>&1 | head -12
    exit 0
  fi
  echo "  等待中... ($i/30) 当前: ${STATUS:-未知}"
done
echo "❌ 60 秒内未检测到 2026.11.11，请手动检查: openclaw gateway status" >&2
exit 1
