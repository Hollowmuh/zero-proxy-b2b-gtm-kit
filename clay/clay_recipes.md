# Clay.com BYOK HTTP API Recipes (Zero Dual-Credit Markup)

## Why Use Clay BYOK HTTP API Columns Instead of Native Marketplace Enrichments?

Native Clay marketplace enrichments trap B2B GTM teams in a **dual-cost squeeze**: you pay both Clay **Action credits** and marked-up **Data credits** (often `$0.05–$0.25/row` across multi-vendor waterfalls), while still suffering from cached/stale tech-stack tags, nested `[object Object]` JSON columns, and proxy timeouts.

By dropping down to Clay's native **HTTP API** enrichment column with your own Apify token (or hosted Polar.sh BYOK API key), you:

1. **Eliminate Clay Data-Credit Markups:** Pay raw zero-proxy API rates (`~$0.004–$0.005/row` on Apify, or flat monthly on Polar.sh).
2. **Pre-Filter Before Expensive Lookups:** Run deterministic domain health, DMARC, tech-stack, and live hiring velocity checks *before* spending waterfall credits on verified emails/phone numbers.
3. **Get Flat, Provenance-Backed JSON:** Zero `[object Object]` columns (`flatOutput: true`) and explicit `null` values instead of hallucinated fill rates.

> **Using Hosted Polar.sh Gateway Instead of Apify Directly?** Replace the Apify URL with `https://<YOUR_GATEWAY_HOST>/v1/audit-domain`, `/v1/ats-jobs`, or `/v1/parse-document` and pass `Authorization: Bearer <YOUR_POLAR_LICENSE_KEY>` — the JSON fields remain identical.

---

## Recipe 1: Domain Tech-Stack, Security, GEO & `llms.txt` Enrichment (`flatOutput: true`)

**Live Apify Store Actor:** `https://apify.com/madeby_saint/domain-seo-tech-auditor`

Replaces expensive BuiltWith (`$295+/mo`) and Wappalyzer (`$450/mo`) lookups while adding DNS/MX/DMARC deliverability checks, SSL health, AI-readiness (`/llms.txt`), and a `0–100` / `A–F` technical grade in a single flat JSON row.

### Clay HTTP API Column Configuration

- **Method:** `POST`
- **Endpoint:**
  ```text
  https://api.apify.com/v2/acts/madeby_saint~domain-seo-tech-auditor/run-sync-get-dataset-items
  ```
- **Headers:**
  ```json
  {
    "Authorization": "Bearer <YOUR_APIFY_TOKEN>",
    "Content-Type": "application/json"
  }
  ```
- **Body (replace `/Domain` with your Clay column token):**
  ```json
  {
    "domains": ["/Domain"],
    "maxDomains": 1,
    "checkDns": true,
    "checkSsl": true,
    "checkRdap": true,
    "checkAiReadiness": true,
    "checkBrokenLinks": true,
    "maxLinksToCheck": 5,
    "flatOutput": true,
    "useApifyProxy": false
  }
  ```
- **Define Outputs / Field Paths to Extract (Zero `[object Object]`):**

| Clay Column Name | JSON Path | Example Value | GTM / Outbound Use |
| :--- | :--- | :--- | :--- |
| `Overall Score` | `[0].overall_score` | `74` | Gate agency outreach (`< 75`) |
| `Audit Grade` | `[0].grade` | `"C"` | Personalized cold-email hook |
| `SEO Score` | `[0].seo_score` | `86` | Technical SEO agency qualification |
| `Security Score` | `[0].security_score` | `53` | Security / MSP pitch angle |
| `AI Readiness Score` | `[0].ai_readiness_score` | `70` | 2026 GEO / AEO audit outreach |
| `Has llms.txt` | `[0].has_llms_txt` | `false` | AI search visibility trigger |
| `Email Provider` | `[0].email_provider` | `"Google Workspace"` | ESP-matched outbound routing |
| `DMARC Policy` | `[0].dmarc_policy` | `"none"` | Deliverability consulting hook |
| `Tech Stack (CSV)` | `[0].tech_stack_csv` | `"Cloudflare, Next.js, GA4"` | ICP filter (no nested array parsing!) |
| `Public Emails` | `[0].emails_csv` | `"sales@acme.com"` | Free `$0` fallback contact |
| `Top Issue` | `[0].top_issue` | `"DMARC policy is p=none"` | Dynamic email first line |
| `Top Fix` | `[0].top_fix` | `"Upgrade DMARC to quarantine/reject"` | Actionable value-first CTA |

- **Clay Conditional Run Formula ("Only run if"):**
  ```javascript
  !!{{Domain}} && !{{Domain}}.includes("gmail.com") && !{{Domain}}.includes("yahoo.com")
  ```
- **Estimated Unit Cost:** `~$0.005 / row` (`$5 / 1,000 accounts`, `$0` proxy cost, `~200ms–2s` per domain). Unreachable/NXDOMAIN targets are not billed.

---

## Recipe 2: Live Multi-ATS Hiring Velocity & First-Time Hire Radar (`outputMode: "company_summary"`)

**Live Apify Store Actor:** `https://apify.com/madeby_saint/unified-ats-hiring-feed`

Avoids the **Clay row-explosion problem** (where fetching raw jobs dumps 200+ rows per company) by returning **1 account-level hiring velocity summary object per Clay row** (`$0.004/record`) across Greenhouse, Ashby, Lever, Workable, SmartRecruiters, Recruitee, Workday, BreezyHR, Pinpoint, Personio, and JazzHR.

### Clay HTTP API Column Configuration

- **Method:** `POST`
- **Endpoint:**
  ```text
  https://api.apify.com/v2/acts/madeby_saint~unified-ats-hiring-feed/run-sync-get-dataset-items
  ```
- **Headers:**
  ```json
  {
    "Authorization": "Bearer <YOUR_APIFY_TOKEN>",
    "Content-Type": "application/json"
  }
  ```
- **Body (pass `/Careers URL` or bare `/Company Slug` for automatic ATS discovery):**
  ```json
  {
    "companies": ["/Careers URL"],
    "outputMode": "company_summary",
    "deltaMode": true,
    "deltaStoreName": "clay-account-hiring-radar",
    "maxJobsPerCompany": 100,
    "maxTotalJobs": 100,
    "includeDescription": false,
    "useApifyProxy": false
  }
  ```
- **Field Paths to Extract into Clay Columns:**

| Clay Column Name | JSON Path | Example Value | Buying Trigger Use Case |
| :--- | :--- | :--- | :--- |
| `ATS Platform` | `[0].ats` | `"ashby"` | Target HR-tech / recruiting buyers by ATS |
| `Total Open Roles` | `[0].total_open_roles` | `182` | Active growth filter (`> 5` roles; true uncapped count on Workday/SmartRecruiters) |
| `New Roles (7d)` | `[0].new_roles_7d` | `6` | High-velocity hiring surge alert |
| `Hiring Velocity Score` | `[0].hiring_velocity_score` | `84` | Account tiering (`A/B/C`) |
| `Top Hiring Signals` | `[0].top_hiring_signals` | `["ai_ml", "engineering", "sales"]` | Department & functional buying intent |
| `First-Time Signals` | `[0].first_time_signals` | `["first_revops_hire", "first_ai_ml_hire"]` | Highest-converting B2B outbound hook |
| `Roles by Department` | `[0].roles_by_department` | `{"Engineering": 64, "Sales": 28}` | Department-level headcount breakdown (real ATS departments) |
| `Remote Ratio (%)` | `[0].remote_ratio_pct` | `38.5` | Distributed-team vs in-office outreach angle |
| `Salary Disclosed (%)` | `[0].disclosed_salary_ratio_pct` | `72.0` | Pay-transparency & recruiting-ops trigger |

> **Want JD-extracted backend tech stacks (`mentioned_technologies` like `["Kubernetes", "Snowflake", "Stripe"]`)?** Run a second filtered call with `outputMode: "jobs"`, `includeDescription: true`, and `maxJobsPerCompany: 5` — each job row returns `mentioned_technologies` alongside `salary_min`, `salary_max`, and `ghost_job_risk`.

- **Recommended Clay Waterfall Gating Pattern (Saves 60%+ Enrichment Spend):**
  1. Run **Recipe 1** on `/Domain`.
  2. Gate **Recipe 2** on `{{Overall Score}} > 0` (skips dead/parked domains).
  3. Gate expensive **Work Email / Mobile Phone** waterfall columns on `{{Total Open Roles}} >= 3 || {{Overall Score}} < 75`.

---

## Recipe 3: Automated PDF, Pitch Deck & Proposal Parsing into Clay AI Columns

Standard web scrapers and Claygent struggle with multi-page PDFs, RFP attachments, financial filings, case studies, and Excel/PowerPoint decks. Use `document-to-markdown-json` to turn any document URL into token-compact Markdown and structured JSON tables that feed cleanly into Clay's **Use AI** column.

### Clay HTTP API Column Configuration

- **Method:** `POST`
- **Endpoint:**
  ```text
  https://api.apify.com/v2/acts/madeby_saint~document-to-markdown-json/run-sync-get-dataset-items
  ```
- **Headers:**
  ```json
  {
    "Authorization": "Bearer <YOUR_APIFY_TOKEN>",
    "Content-Type": "application/json"
  }
  ```
- **Body:**
  ```json
  {
    "urls": ["/Document URL"],
    "extractTables": true,
    "chunkForRag": false,
    "maxPagesPerDocument": 50
  }
  ```
- **Field Paths to Extract:**
  - `Doc Type`: `[0].file_type` (`pdf`, `docx`, `pptx`, `xlsx`, `csv`, `html`)
  - `Page Count`: `[0].page_count`
  - `Word Count`: `[0].word_count`
  - `Estimated Tokens`: `[0].estimated_tokens`
  - `Tables Count`: `[0].tables_count`
  - `Clean Markdown`: `[0].markdown`
  - `Extracted Tables JSON`: `[0].tables`

### Companion Clay "Use AI" Prompt (Drop Directly After Recipe 3)

```text
You are a B2B analyst reviewing a parsed prospect document.
File Type: {{Doc Type}} ({{Page Count}} pages)

Extracted Document Markdown:
{{Clean Markdown}}

Extracted Structured Tables (JSON):
{{Extracted Tables JSON}}

Return strict JSON with these exact keys (use null if not explicitly stated; never guess):
{
  "organization_name": "string or null",
  "core_products_or_services": ["string"],
  "stated_priorities_or_pain_points": ["string"],
  "pricing_or_budget_figures": ["string"],
  "key_dates_or_deadlines": ["string"],
  "one_sentence_outreach_angle": "string"
}
```

---

## Clay Bulk Concurrency & Rate-Limit Settings

When enriching 1,000–25,000 rows in Clay:
1. Open the HTTP API column settings -> **Define Rate Limit**: set **Request Limit = `5`**, **Duration = `1000` ms** (prevents burst `429` throttling while enriching ~1,000 rows in ~3–4 minutes).
2. Enable **Auto-update** only after validating your JSON paths on the first **10 rows**.
3. Set **Remove empty values** carefully — preserve `null` outputs so downstream formulas can distinguish `"checked, not found"` from `"never ran"`.
