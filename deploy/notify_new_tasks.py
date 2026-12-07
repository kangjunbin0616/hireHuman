#!/usr/bin/env python3
"""轮询 hireHuman 任务库，有新任务就推 QQ。"""
import json
import os
import sqlite3
import sys

DB = os.environ.get("HIREHUMAN_DB", "/opt/hirehuman/data/tasks.db")

# 测试单不通知：自己联调时下单不能被当成真实客户
TEST_MARKERS = ("test task", "[test]", "from the founder", "smoke test",
                "lorem ipsum", "测试单")
STATE = "/opt/hirehuman/data/.notify_state"
sys.path.insert(0, "/root/.dsh/im/demand-radar")

def main() -> int:
    if not os.path.exists(DB):
        return 0
    last = ""
    if os.path.exists(STATE):
        last = open(STATE).read().strip()
    conn = sqlite3.connect(DB)
    rows = conn.execute(
        "SELECT id, capability, city, description, budget_usd, status, created_at"
        " FROM tasks WHERE created_at > ? AND status != 'rejected'"
        " ORDER BY created_at", (last,)).fetchall()
    real = []
    for row in rows:
        blob = (row[3] or "").lower()
        if any(m in blob for m in TEST_MARKERS):
            continue                      # 测试单：跳过通知，但仍推进游标
        real.append(row)
    skipped = len(rows) - len(real)
    rows = real
    conn.close()
    if not rows:
        if skipped:
            print(f"[skip] 忽略 {skipped} 条测试单", file=sys.stderr)
        return 0

    lines = []
    for tid, cap, city, desc, budget, status, created in rows:
        lines.append(f"· {tid}\n  {cap} · {city} · ${budget:.0f} · {status}\n  {(desc or '')[:120]}")

    msg = ("【hireHuman 新单 · {} 条】\n\n{}\n\n"
           "接口 https://v2rayown.duckdns.org/mcp").format(len(rows), "\n\n".join(lines))
    try:
        from demand_radar import push_qq
        push_qq.send_long(msg, dry_run=False)
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] QQ 推送失败：{exc}", file=sys.stderr)
        return 1

    try:
        open(STATE, "w").write(rows[-1][6])
    except OSError as exc:
        # 状态写不进去（权限/只读）时不能崩，否则每次都会重复通知
        print(f"[warn] 状态写入失败：{exc}", file=sys.stderr)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
