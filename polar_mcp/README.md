# Hosted FastAPI + Streamable HTTP `/mcp` Gateway (Polar.sh Monetized)

Monetize your 3 zero-proxy Apify Actors **outside the Apify Store** as a recurring SaaS API + hosted MCP server billed via **Polar.sh** (`5% + $0.50` MoR, Nigeria payouts supported via Stripe Connect Express) and distributed for free on **Glama**, **Smithery**, and **PulseMCP**.

## Exposed Endpoints

| Method & Path | Auth | Purpose |
| :--- | :---: | :--- |
| `GET /` | Public | Service metadata & endpoint map |
| `GET /health` | Public | Container healthcheck & backend readiness |
| `POST /mcp` | Polar Bearer Key | Streamable HTTP MCP JSON-RPC (`audit_domain`, `fetch_ats_jobs`, `parse_document`) |
| `POST /v1/audit-domain` | Polar Bearer Key | Forwards to `madeby_saint~domain-seo-tech-auditor` (`flatOutput: true`) |
| `POST /v1/ats-jobs` | Polar Bearer Key | Forwards to `madeby_saint~unified-ats-hiring-feed` (`outputMode`, `deltaMode`) |
| `POST /v1/parse-document` | Polar Bearer Key | Forwards to `madeby_saint~document-to-markdown-json` (`chunkForRag`, `extractTables`) |

> Customers only ever hold their **Polar.sh License Key** (`Authorization: Bearer <POLAR_LICENSE_KEY>`). Your operator `APIFY_API_TOKEN` stays strictly server-side and is scrubbed from every error log by `redact_secrets()`.

---

## 1. Environment Variables

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `POLAR_ORGANIZATION_ID` | Prod | `""` | Your Polar.sh Organization UUID (from Polar Dashboard -> Settings). |
| `POLAR_DEV_MODE` | Local only | `false` | Set `true` locally to bypass Polar.sh API validation during development. |
| `POLAR_DEV_API_KEY` | Optional | `""` | Optional fixed dev key enforced when `POLAR_DEV_MODE=true`. |
| `POLAR_CACHE_TTL_SEC` | No | `60` | Cache duration for validated `granted` license keys (disabled when `POLAR_INCREMENT_USAGE > 0`). |
| `POLAR_INCREMENT_USAGE` | No | `0` | Set to `1` if your Polar License Key benefit enforces per-call usage limits. |
| `APIFY_API_TOKEN` | Prod | `""` | Operator Apify token used server-side to call the 3 Actors. |
| `GATEWAY_BACKEND` | No | `apify` | `apify` (recommended hosted mode) or `local`. |
| `PORT` | No | `8080` | HTTP port bound by `uvicorn`. |

---

## 2. Local Quick-Start & Verification

```bash
cd distribution/polar_mcp
pip install -r requirements.txt

# Run locally with dev auth bypass
POLAR_DEV_MODE=true APIFY_API_TOKEN=<YOUR_APIFY_TOKEN> uvicorn app:app --host 0.0.0.0 --port 8080
```

Test health & REST endpoints:

```bash
curl http://127.0.0.1:8080/health

curl -X POST http://127.0.0.1:8080/v1/audit-domain \
  -H "Authorization: Bearer dev-local-test" \
  -H "Content-Type: application/json" \
  -d '{"domains": ["example.com"], "flatOutput": true}'
```

---

## 3. Polar.sh Setup for Nigeria (Stripe Connect Express)

1. Sign up at [polar.sh](https://polar.sh) with GitHub (`hollowmuh`) and create your Organization.
2. Under **Finance -> Payout Account**, complete **Stripe Connect Express** onboarding selecting **Nigeria** as your country (have your Nigerian International Passport/NIN and bank details ready).
   - **Verification tip:** Before scaling marketing traffic, run a `$5` test checkout or self-payout to confirm your Nigeria Stripe Express settlement path clears smoothly.
3. Under **Products -> Create Product**, create two recurring subscription tiers:
   - **Starter API & MCP (`$19/mo`):** Attach a **License Key** benefit (prefix e.g. `GTM-`, optional monthly usage limit e.g. `2,500` calls).
   - **Pro / Agency API & MCP (`$49/mo`):** Attach a **License Key** benefit (prefix `GTMPRO-`, e.g. `10,000` calls/mo).
4. Copy your **Organization ID (UUID)** from **Settings -> General** into `POLAR_ORGANIZATION_ID`.
5. Polar acts as Merchant of Record (`5% + $0.50` starter fee, `+1.5%` international cards) and handles global VAT/sales tax automatically.

---

## 4. One-Command Cloud Deployment Options

### Option A: Railway (Fastest — 2 Minutes)
1. Push `distribution/polar_mcp/` to your GitHub repo (or a dedicated public MCP showcase repo containing `glama.json` at repo root).
2. In Railway: **New Project -> Deploy from GitHub Repo**, set **Root Directory** to `distribution/polar_mcp` (auto-detects `Dockerfile`).
3. Add Variables: `POLAR_ORGANIZATION_ID`, `APIFY_API_TOKEN`, `POLAR_DEV_MODE=false`.
4. Generate a Railway public domain (e.g. `https://gtm-mcp.up.railway.app`).

### Option B: Fly.io (`fly launch`)
```bash
cd distribution/polar_mcp
fly launch --no-deploy --name b2b-gtm-rag-mcp --region lhr
fly secrets set POLAR_ORGANIZATION_ID="<YOUR_POLAR_ORG_UUID>" APIFY_API_TOKEN="<YOUR_APIFY_TOKEN>" POLAR_DEV_MODE="false"
fly deploy
```

### Option C: AWS Lightsail Containers (`$7/mo` Nano)
```bash
docker build -t b2b-gtm-rag-mcp:latest ./distribution/polar_mcp
# Push image via `aws lightsail push-container-image` and deploy container service on port 8080
# with env vars POLAR_ORGANIZATION_ID, APIFY_API_TOKEN, POLAR_DEV_MODE=false
```

---

## 5. Client Connection Snippets (Claude Desktop & Cursor)

### Cursor / Claude Streamable HTTP MCP Config
```json
{
  "mcpServers": {
    "b2b-gtm-rag": {
      "url": "https://<YOUR_GATEWAY_HOST>/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_POLAR_LICENSE_KEY>"
      }
    }
  }
}
```

---

## 6. Free MCP Directory Listing Checklist (Zero Ad Spend Traffic)

1. **Glama (`glama.ai/mcp/servers`):**
   - Place `glama.json` (already included with `"maintainers": ["hollowmuh"]`) at the root of your public MCP showcase GitHub repo.
   - Submit the repo URL on Glama and verify the ownership claim to target **Grade A/B** (strict Pydantic input validation, read-only `ToolAnnotations`, Bearer auth, non-root `Dockerfile`, `HEALTHCHECK`).
2. **Smithery (`smithery.ai`):**
   - Submit your hosted Streamable HTTP `/mcp` URL + Polar checkout link so Claude/Cursor users can install in 1 click and paste their Polar license key.
3. **PulseMCP (`pulsemcp.com`):**
   - Submit your server highlighting **token-efficient flat JSON**, **zero-proxy speed**, and **3 read-only B2B + RAG tools** (`audit_domain`, `fetch_ats_jobs`, `parse_document`).
4. **Postman API Network (Bonus Free Channel):**
   - Export `https://<YOUR_GATEWAY_HOST>/openapi.json` directly into a public Postman Collection linked to your Polar.sh checkout page.
