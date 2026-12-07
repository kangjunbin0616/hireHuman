#!/usr/bin/env bash
# 一键部署/更新 hireHuman 到本机
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/hirehuman
WELL=/var/www/hirehuman/.well-known

mkdir -p "$APP/src" "$APP/data" "$WELL"
rsync -a --delete "$SRC/src/" "$APP/src/"
cp "$SRC/deploy/well-known/"*.json "$WELL/"
cp "$SRC/deploy/hirehuman.service" /etc/systemd/system/hirehuman.service
cp "$SRC/deploy/nginx.conf" /etc/nginx/conf.d/hirehuman.conf

systemctl daemon-reload
systemctl enable --now hirehuman.service
systemctl restart hirehuman.service
nginx -t
systemctl reload nginx
sleep 2
curl -fsS https://v2rayown.duckdns.org/health
