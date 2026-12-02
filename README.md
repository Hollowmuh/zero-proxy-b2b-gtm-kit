# Zero-Proxy B2B GTM & AI-Agent Starter Kit (n8n + Clay BYOK + Apify + MCP)

[![Domain GEO & Tech Auditor](https://img.shields.io/badge/Apify_Store-Domain_GEO_%26_Tech_Auditor-00C853?style=for-the-badge)](https://apify.com/madeby_saint/domain-seo-tech-auditor)
[![Multi-ATS Hiring Feed](https://img.shields.io/badge/Apify_Store-Multi--ATS_Hiring_Feed_(11_Boards)-2962FF?style=for-the-badge)](https://apify.com/madeby_saint/unified-ats-hiring-feed)

Production-ready **n8n Lite workflow JSONs**, **Clay.com BYOK HTTP API recipes**, and a **FastAPI + Streamable HTTP `/mcp` server** backed by live, zero-proxy pure-HTTP Apify APIs (`$0` residential proxies, `$0` Chromium bloat, deterministic flat JSON).

> **Run free right now:** A free Apify account includes `$5/month` in starter credits — enough for **~1,000 domain audits** or **~1,250 ATS hiring records** with zero credit card required.

---

## Live Public APIs Included

| API | Live Apify Store Link | Pricing (Pay-Per-Event) | What It Replaces |
| :--- | :--- | :--- | :--- |
| **1. Domain GEO, Tech-Stack & Security Auditor** | [`madeby_saint/domain-seo-tech-auditor`](https://apify.com/madeby_saint/domain-seo-tech-auditor) | `$5 / 1,000 domains` (`$0.005/domain`, `$0` on unreachable domains) | BuiltWith (`$295+/mo`), Wappalyzer (`$450/mo`), manual DNS/DMARC & `/llms.txt` checks |
| **2. Unified Multi-ATS Hiring Intent Feed** | [`madeby_saint/unified-ats-hiring-feed`](https://apify.com/madeby_saint/unified-ats-hiring-feed) | `$4 / 1,000 records` (`$0.004/record`, Delta Mode skips unchanged records) | Flaky browser job scrapers, residential proxy bills, 200-row Clay table explosions |

*(Universal PDF/DOCX/PPTX/XLSX-to-Markdown + JSON Tables + RAG Chunker API launching next on the same zero-proxy stack.)*

---

## Live Verified Cloud Benchmarks (`512 MB`, Zero Proxies)

### 1. Domain GEO, Tech-Stack & Security Auditor (`v0.3.2`)
- **151 tech-stack signatures** split into `core_stack`, `third_party_tools`, and DNS `verified_saas` — every match includes exact evidence so outbound teams avoid false positives.
- **DNS & Email Deliverability:** MX, SPF, DMARC (including `pct >= 50` Gmail/Yahoo bulk-sender check), CAA, MTA-STS, TLS-RPT, BIMI, DNSSEC, multi-DNS provider labels (`AWS Route 53 + NS1`), SSL expiry, and RDAP domain age (with automatic `429` retry handling).
- **2026 GEO / AI-Search Readiness:** Per-bot `robots.txt` access (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `Claude-SearchBot`, `PerplexityBot`, `Google-Extended`), `/llms.txt` and `/llms-full.txt`, WAF challenge detection (`blocked_by_waf: true`, `seo_measured: false`), and `js_only_shell_risk` detection.
- **Clay-Native `flatOutput: true`:** Zero `[object Object]` nested columns.

```bash
curl -X POST "https://api.apify.com/v2/acts/madeby_saint~domain-seo-tech-auditor/run-sync-get-dataset-items" \
  -H "Authorization: Bearer <YOUR_APIFY_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "domains": ["stripe.com", "github.com"],
    "flatOutput": true,
    "checkDns": true,
    "checkSsl": true,
    "checkRdap": true,
    "checkAiReadiness": true,
    "useApifyProxy": false
  }'
```

### 2. Unified Multi-ATS Hiring Intent Feed (`v0.1.5`)
- **11 Zero-Auth Public ATS Boards:** Greenhouse, Ashby, Lever, Workable, SmartRecruiters, Recruitee, Workday, BreezyHR, Pinpoint, Personio, and JazzHR.
- **Smart Auto-Discovery:** Pass bare company names (e.g., `"ramp"`) or careers URLs — probes public boards concurrently and picks the live board with the highest open role count (`ramp` -> Ashby `182` open roles).
- **True Uncapped Totals & Real Departments:** Reports true server totals (e.g., `smartrecruiters:BoschGroup` -> `5,194` open roles) with real department breakdowns, newest-first sorting, JD-extracted `mentioned_technologies`, salary disclosure ratios, and ghost-job risk scoring.
- **Account-Level Clay Mode (`outputMode: "company_summary"`):** Returns **1 clean velocity row per company** instead of exploding Clay tables with 200+ raw postings.
- **Cross-Run `deltaMode: true`:** Skips previously seen jobs and unchanged company summaries before billing.

```bash
curl -X POST "https://api.apify.com/v2/acts/madeby_saint~unified-ats-hiring-feed/run-sync-get-dataset-items" \
  -H "Authorization: Bearer <YOUR_APIFY_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "companies": ["ramp", "greenhouse:intercom", "smartrecruiters:BoschGroup"],
    "outputMode": "company_summary",
    "maxJobsPerCompany": 10,
    "useApifyProxy": false
  }'
```

---

## What's Inside This Repository

| Path | Description |
| :--- | :--- |
| [`n8n/lite_01_domain_geo_tech_auditor.json`](n8n/lite_01_domain_geo_tech_auditor.json) | 1-click importable n8n workflow: audit any domain into flat SEO, DMARC, tech-stack & `/llms.txt` fields. |
| [`n8n/lite_02_multi_ats_hiring_feed.json`](n8n/lite_02_multi_ats_hiring_feed.json) | 1-click importable n8n workflow: pull newest-first jobs + hiring velocity across 11 ATS boards. |
| [`clay/clay_recipes.md`](clay/clay_recipes.md) | Copy-paste Clay.com BYOK HTTP API column definitions (zero dual-credit markup, exact JSON paths, waterfall gating formulas). |
| [`polar_mcp/`](polar_mcp/) + [`glama.json`](glama.json) | FastAPI + Streamable HTTP `/mcp` gateway (`Dockerfile` included) for Claude Desktop, Cursor, and Polar.sh SaaS licensing. |

---

## 2-Minute n8n Quick-Start

1. Download either `.json` file from [`n8n/`](n8n/).
2. In n8n, open **Workflows -> Add Workflow -> Menu (`...`) -> Import from File...**.
3. Replace `<YOUR_APIFY_TOKEN>` in the HTTP Request node's `Authorization` header (or switch to n8n **Header Auth** credentials).
4. Click **Test workflow**.

---

## Need Custom Zero-Proxy Apify Actors, n8n/Clay Pipelines, or Hosted MCP Servers?

Built and maintained by **Abdul-Mueez Olomu** (Python / FastAPI / AI Systems Engineer).

- **Quick n8n / Clay BYOK Sprint:** `$500` (2–3 days)
- **Custom Zero-Proxy Apify Actor:** `$1,000–$1,500` (4–6 days)
- **Monthly GTM / AI Automation Retainer:** `$1,500–$2,500/mo`

**Contact:** `abdulofmueez@gmail.com` · GitHub: [`https://github.com/Hollowmuh`](https://github.com/Hollowmuh)
