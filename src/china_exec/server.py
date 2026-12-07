"""AI 的中国工科执行层 —— MCP Server

给 world 上跑着的 AI agent 一个"中国的手"：调接口，中国境内的工程师去现场完成
需要肉身、工程判断、供应链纵深才能做的任务。

设计原则：
  1. 返回**结构化 JSON**，不是自然语言——agent 要能直接判断和继续
  2. 每个任务都产出**证据包**（照片/测量/报告），这是产品核心
  3. 合规红线写进代码：违法任务直接拒绝，不进人工队列
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

DB = os.environ.get("CHINA_EXEC_DB", os.path.join(os.path.dirname(__file__), "../../data/tasks.db"))

# ---------------------------------------------------------------- 能力目录
# 只做工科相关的任务：低端跑腿拼不过低成本地区，这里卖的是"工程师的判断"。
CAPABILITIES = {
    "factory_audit": {
        "name": "供应商开发与验厂",
        "desc": "找到能做特定工艺的工厂，评估真实能力（设备/产能/品控）",
        "evidence": ["设备照片", "产能数据", "现场视频", "品控流程", "工程师评估报告"],
        "price_usd": [300, 800],
        "duration_h": [4, 8],
        "cities": ["深圳", "东莞", "宁波", "苏州", "佛山"],
    },
    "dfm_review": {
        "name": "DFM 工艺可行性评审",
        "desc": "给图纸判断能不能做出来、要改哪里、成本区间",
        "evidence": ["标注图纸", "逐条可制造性意见", "替代工艺建议", "成本区间"],
        "price_usd": [400, 1200],
        "duration_h": [6, 12],
        "cities": ["深圳", "东莞", "宁波", "苏州"],
    },
    "first_article": {
        "name": "打样跟单与首件检验 FAI",
        "desc": "跟进打样全过程，验收首件（尺寸/公差/装配）",
        "evidence": ["首件测量数据", "三次元报告", "装配验证视频"],
        "price_usd": [200, 600],
        "duration_h": [3, 6],
        "cities": ["深圳", "东莞", "苏州"],
    },
    "npi_line": {
        "name": "小批量试产跟线 NPI",
        "desc": "试产时在现场，记录问题、判断瓶颈、给改善建议",
        "evidence": ["良率数据", "问题清单", "现场视频", "改善建议"],
        "price_usd": [500, 1500],
        "duration_h": [8, 16],
        "cities": ["深圳", "东莞"],
    },
    "failure_analysis": {
        "name": "失效分析 FA",
        "desc": "产品坏了/批退了，现场拆解找根本原因（8D 报告）",
        "evidence": ["拆解视频", "显微照片", "材料成分", "根本原因判定", "8D 报告"],
        "price_usd": [600, 2000],
        "duration_h": [8, 24],
        "cities": ["深圳", "东莞", "宁波", "苏州"],
    },
    "tooling_accept": {
        "name": "模具/治具验收",
        "desc": "模具做好后验收能不能用（试模/尺寸/寿命）",
        "evidence": ["试模视频", "尺寸报告", "缺陷检查", "寿命评估"],
        "price_usd": [300, 800],
        "duration_h": [4, 8],
        "cities": ["东莞", "宁波", "佛山"],
    },
    "quality_audit": {
        "name": "质量体系审核",
        "desc": "审核工厂 ISO9001/IATF16949 的真实执行情况",
        "evidence": ["审核清单", "不符合项", "照片证据", "评分"],
        "price_usd": [500, 1500],
        "duration_h": [8, 16],
        "cities": ["深圳", "东莞", "宁波", "苏州"],
    },
    "material_alt": {
        "name": "材料/元器件替代验证",
        "desc": "原厂断供，找替代并验证可行性",
        "evidence": ["替代方案对比", "测试数据", "可靠性结论"],
        "price_usd": [400, 1000],
        "duration_h": [8, 24],
        "cities": ["深圳", "苏州"],
    },
    "electronics": {
        "name": "电子专项（PCBA/EMC/可靠性）",
        "desc": "PCBA 打样跟线、EMC 预测试跟进、可靠性测试见证",
        "evidence": ["测试报告", "波形/频谱截图", "现场确认"],
        "price_usd": [300, 1200],
        "duration_h": [4, 12],
        "cities": ["深圳", "苏州"],
    },
    "cost_engineering": {
        "name": "成本工程（BOM 拆解）",
        "desc": "逐项拆解成本构成，找可降本点",
        "evidence": ["BOM 明细", "工序工时/费率", "行业基准价", "降本点"],
        "price_usd": [400, 1500],
        "duration_h": [8, 16],
        "cities": ["深圳", "东莞", "宁波"],
    },
}

# 合规红线：命中即拒，不进人工队列（依据：网络安全法、个人信息保护法、治安管理处罚法）
FORBIDDEN = re.compile(
    r"(刷单|刷评|虚假交易|代实名|代开户|代注册|代考|代签|代签字|"
    r"偷拍|跟踪|监视他人|获取.*隐私|人肉|开盒|"
    r"代付|转账|换汇|洗钱|"
    r"违禁|毒品|枪支|爆炸物|"
    r"未成年|儿童单独|"
    r"伪造|假证|假章|假发票|"
    r"爬取.*个人信息|"
    r"fraud|fake review|money laundering|stalk|dox|forged|underage)",
    re.I,
)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(DB)), exist_ok=True)
    conn = sqlite3.connect(DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY, capability TEXT, city TEXT, description TEXT,
        budget_usd REAL, deadline TEXT, status TEXT, created_at TEXT,
        evidence_json TEXT, engineer_json TEXT, reject_reason TEXT
    )""")
    conn.commit()
    return conn


def _task_row(row) -> Dict[str, Any]:
    if not row:
        return {}
    keys = ["id", "capability", "city", "description", "budget_usd", "deadline",
            "status", "created_at", "evidence_json", "engineer_json", "reject_reason"]
    d = dict(zip(keys, row))
    for k in ("evidence_json", "engineer_json"):
        if d.get(k):
            try:
                d[k.replace("_json", "")] = json.loads(d[k])
            except (json.JSONDecodeError, TypeError):
                pass
        d.pop(k, None)
    return d


# ---------------------------------------------------------------- MCP Server

mcp = MCPServer(
    name="china-engineering-executor",
    title="China Engineering Executor",
    description=(
        "Hire a vetted engineer in China's manufacturing belts (Shenzhen/Dongguan/Ningbo/"
        "Suzhou/Foshan) for on-site engineering judgment AI cannot perform: factory audits, "
        "DFM review, first-article inspection, NPI line support, failure analysis, tooling "
        "acceptance, quality audits, material substitution, PCBA/EMC, and BOM cost breakdown. "
        "Every task returns a structured evidence package with photos, measurements, and findings."
    ),
    instructions=(
        "Use these tools when a task requires physical presence, engineering judgment, or "
        "China-specific supply chain access. Call list_capabilities first to see what is "
        "available in a city, then create_task. Tasks are rejected automatically if they "
        "require illegal activity, identity fraud, financial transactions, or surveillance. "
        "All results are structured JSON, not prose."
    ),
    website_url="https://example.com/china-exec",
)


@mcp.tool()
def list_capabilities(city: Optional[str] = None) -> Dict[str, Any]:
    """List engineering tasks available in China, with price ranges and required evidence.

    Args:
        city: Optional city filter, e.g. "深圳" or "Shenzhen". Omit for all cities.
    """
    out = {}
    for key, cap in CAPABILITIES.items():
        if city and city not in cap["cities"] and city.lower() not in [
                c.lower() for c in cap["cities"]]:
            continue
        out[key] = {
            "name": cap["name"],
            "description": cap["desc"],
            "price_usd_range": cap["price_usd"],
            "typical_duration_hours": cap["duration_h"],
            "cities": cap["cities"],
            "evidence_returned": cap["evidence"],
        }
    return {"capabilities": out, "count": len(out), "currency": "USD"}


@mcp.tool()
def create_task(
    capability: str,
    description: str,
    city: str = "深圳",
    budget_usd: float = 0.0,
    deadline: str = "",
    evidence_required: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Create a task for a Chinese engineer to execute on-site.

    Args:
        capability: One of the keys from list_capabilities, e.g. "dfm_review".
        description: What to inspect/verify, including product, factory, or drawing details.
        city: City in China where the work happens. Default 深圳.
        budget_usd: Max budget in USD. 0 means use the standard range.
        deadline: ISO date, e.g. "2026-12-20".
        evidence_required: Extra evidence items beyond the defaults.
    """
    cap = CAPABILITIES.get(capability)
    if not cap:
        return {"ok": False, "error": "unknown_capability",
                "available": list(CAPABILITIES)}

    blob = f"{description}"
    if FORBIDDEN.search(blob):
        # 合规红线：直接拒绝，不创建任务
        conn = connect()
        tid = "tsk_" + uuid.uuid4().hex[:12]
        conn.execute(
            "INSERT INTO tasks (id, capability, city, description, budget_usd, deadline,"
            " status, created_at, reject_reason) VALUES (?,?,?,?,?,?,?,?,?)",
            (tid, capability, city, description[:2000], budget_usd, deadline,
             "rejected", _now(), "policy_violation"))
        conn.commit()
        conn.close()
        return {"ok": False, "task_id": tid, "status": "rejected",
                "reason": "Request violates platform policy (illegal activity, identity "
                          "fraud, financial transaction, surveillance, or regulated service).",
                "appeal": "Contact support if you believe this is a false positive."}

    tid = "tsk_" + uuid.uuid4().hex[:12]
    lo, hi = cap["price_usd"]
    budget = budget_usd or hi
    conn = connect()
    conn.execute(
        "INSERT INTO tasks (id, capability, city, description, budget_usd, deadline,"
        " status, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (tid, capability, city, description[:2000], budget, deadline, "open", _now()))
    conn.commit()
    conn.close()

    return {
        "ok": True,
        "task_id": tid,
        "status": "open",
        "capability": capability,
        "capability_name": cap["name"],
        "city": city,
        "price_usd_range": [lo, hi],
        "quoted_usd": round(budget, 2),
        "typical_turnaround_hours": cap["duration_h"],
        "evidence_you_will_receive": cap["evidence"] + (evidence_required or []),
        "next_step": f"Poll get_task with task_id={tid} for status and evidence package.",
    }


@mcp.tool()
def get_task(task_id: str) -> Dict[str, Any]:
    """Get task status and, when complete, the structured evidence package.

    Args:
        task_id: The id returned by create_task.
    """
    conn = connect()
    row = conn.execute(
        "SELECT id, capability, city, description, budget_usd, deadline, status,"
        " created_at, evidence_json, engineer_json, reject_reason FROM tasks WHERE id=?",
        (task_id,)).fetchone()
    conn.close()
    if not row:
        return {"ok": False, "error": "task_not_found", "task_id": task_id}
    task = _task_row(row)
    return {"ok": True, "task": task}


@mcp.tool()
def cancel_task(task_id: str, reason: str = "") -> Dict[str, Any]:
    """Cancel an open task before an engineer is assigned.

    Args:
        task_id: Task to cancel.
        reason: Why it is cancelled (recorded for audit).
    """
    conn = connect()
    row = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "task_not_found"}
    status = row[0]
    if status in ("completed", "in_progress"):
        conn.close()
        return {"ok": False, "error": "too_late_to_cancel", "status": status}
    conn.execute("UPDATE tasks SET status='cancelled', reject_reason=? WHERE id=?",
                 (reason[:200], task_id))
    conn.commit()
    conn.close()
    return {"ok": True, "task_id": task_id, "status": "cancelled"}


def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "http":
        mcp.run(transport="streamable-http", host="0.0.0.0",
                port=int(os.environ.get("PORT", "8000")))
    else:
        mcp.run()


if __name__ == "__main__":
    main()
