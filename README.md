# hireHuman — China Engineering Executor (MCP Server)

Hire a **vetted engineer in China's manufacturing belts** for work an AI agent cannot do:
being physically on a factory floor and making an engineering judgment.

This is not a runner/errand marketplace. Low-cost labor regions can beat any errand price.
What they cannot provide is a process engineer standing next to an injection molding machine
at 2am deciding whether the defect is tooling, parameters, or assembly sequence.

---

## What an agent can delegate

| Capability | What it does | Price (USD) | Evidence returned |
|---|---|---|---|
| `factory_audit` | Find and assess a factory's real capability (equipment, capacity, QC) | 300–800 | equipment photos, capacity data, site video, engineer report |
| `dfm_review` | Judge whether a drawing is manufacturable, what to change, cost band | 400–1200 | marked-up drawing, itemized DFM findings, cost range |
| `first_article` | Follow sampling and accept the first article (FAI) | 200–600 | dimensional data, CMM report, assembly video |
| `npi_line` | Be on the pilot line, record issues, find the bottleneck | 500–1500 | yield data, issue list, site video, improvements |
| `failure_analysis` | Tear down a failed unit on site, find root cause, write 8D | 600–2000 | teardown video, microscopy, material analysis, 8D |
| `tooling_accept` | Accept a mold/jig: trial shots, dimensions, life estimate | 300–800 | trial video, dimensional report, defect check |
| `quality_audit` | Audit actual ISO9001/IATF16949 execution (not just the certificate) | 500–1500 | checklist, nonconformities, photo evidence |
| `material_alt` | Find and validate a substitute for an EOL part | 400–1000 | alternatives compared, test data, reliability verdict |
| `electronics` | PCBA build follow-up, EMC pre-test, reliability witness | 300–1200 | test reports, waveform/spectrum captures |
| `cost_engineering` | Break down a quoted price into BOM + labor + overhead | 400–1500 | BOM detail, cycle times, benchmarks, cost-down levers |

Cities: 深圳 Shenzhen · 东莞 Dongguan · 宁波 Ningbo · 苏州 Suzhou · 佛山 Foshan

---

## Tools

```jsonc
list_capabilities(city?)            // what is available, prices, evidence
create_task(capability, description, city, budget_usd, deadline, evidence_required)
get_task(task_id)                   // status + evidence package (structured JSON)
cancel_task(task_id, reason)
```

All responses are structured JSON, not prose, so an agent can branch on them directly.

---

## Live endpoint

```
https://v2rayown.duckdns.org/mcp      (streamable HTTP, TLS)
https://v2rayown.duckdns.org/health   (health check)
```

Listed in the official MCP Registry as `io.github.kangjunbin0616/hirehuman`.

## Install

### Option A — run locally (stdio)

```jsonc
// Claude Desktop / Cursor / any MCP client
{
  "mcpServers": {
    "china-engineering-executor": {
      "command": "python",
      "args": ["-m", "hirehuman.server"],
      "env": { "HIREHUMAN_DB": "/path/to/tasks.db" }
    }
  }
}
```

### Option B — remote (streamable HTTP)

```bash
MCP_TRANSPORT=http PORT=8000 python -m hirehuman.server
```

```jsonc
{ "mcpServers": { "china-engineering-executor": { "url": "https://your-host/mcp" } } }
```

---

## Policy: what is refused automatically

Requests are screened before a task is created. The following are rejected and logged,
with no human in the loop:

```
illegal activity · identity fraud · account registration on behalf of someone
exam forgery · signature forgery · surveillance or privacy acquisition
fake reviews or ghost orders · financial transfer / FX / payment on behalf
regulated professions (legal, medical, construction certification, accreditation)
items involving minors · counterfeit documents · anything endangering safety
```

Rationale: 网络安全法, 个人信息保护法, 治安管理处罚法. A platform in this position
dies the first time it is used for something illegal, so the filter is code, not policy prose.

---

## Example agent flow

```
agent → list_capabilities(city="东莞")
      → create_task(capability="dfm_review",
                     description="Evaluate this ABS enclosure: 3.2mm→1.8mm wall
                                  transition, no draft on side ribs, 2 slides",
                     city="东莞", budget_usd=800)
      ← { task_id, quoted_usd: 800, turnaround: 6-12h }
      → get_task(task_id)        // poll
      ← { status: "completed",
          evidence: { findings: [...], cost_range: {...},
                      attachments: [drawing.pdf, site video, equipment photos] } }
```

---

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e .
HIREHUMAN_DB=./data/tasks.db python -m hirehuman.server
```

Test the MCP handshake:

```bash
python test_client.py
```

## Status

v0.1.0 — interface and tool contract. Supply network is being built city by city,
starting with Shenzhen and Dongguan. Early tasks are executed by the founding engineer.
