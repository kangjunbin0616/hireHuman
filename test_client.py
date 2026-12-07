import asyncio, os, sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(
        command="/root/.dsh/im/.venv/bin/python",
        args=["-m", "china_exec.server"],
        env={**os.environ, "PYTHONPATH": "/root/.dsh/im/china-exec/src",
             "CHINA_EXEC_DB": "/root/.dsh/im/china-exec/data/tasks.db"},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print("server:", init.server_info.name, init.server_info.version)
            tools = await session.list_tools()
            print("工具:", [t.name for t in tools.tools])
            res = await session.call_tool("list_capabilities", {"city": "东莞"})
            import json
            payload = json.loads(res.content[0].text)
            print("东莞能力数:", payload["count"])
            res2 = await session.call_tool("create_task", {
                "capability": "factory_audit",
                "description": "Audit a Dongguan injection molding factory: 12 machines, check IQC process and tooling maintenance records",
                "city": "东莞", "budget_usd": 600})
            print("创建:", json.loads(res2.content[0].text)["task_id"])

asyncio.run(main())
