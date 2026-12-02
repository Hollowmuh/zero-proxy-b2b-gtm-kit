"""Hosted FastAPI + Streamable HTTP /mcp Gateway with Polar.sh License Key Auth.

Monetizes the zero-proxy Apify Actor suite outside Apify Store via Polar.sh
Merchant-of-Record license keys and MCP registries (Glama, Smithery, PulseMCP):
  - GET  /                  : Public service info & endpoint map
  - GET  /health            : Public readiness & backend configuration probe
  - POST /mcp               : Authenticated Streamable HTTP MCP endpoint
  - POST /v1/audit-domain   : Domain tech-stack, DNS/SSL/RDAP & GEO/llms.txt auditor
  - POST /v1/ats-jobs       : Unified Multi-ATS hiring feed & velocity summary
  - POST /v1/parse-document : Universal PDF/DOCX/PPTX/XLSX/HTML to Markdown & RAG chunks

Customer authentication:
  - Production (`POLAR_DEV_MODE=false`): Validates Bearer / X-API-Key tokens against
    `POST https://api.polar.sh/v1/customer-portal/license-keys/validate`.
  - Local development (`POLAR_DEV_MODE=true`): Bypasses Polar network validation
    (optionally checking `POLAR_DEV_API_KEY` if set).
"""

from __future__ import annotations

import hashlib
import hmac
import importlib
import logging
import os
import re
import sys
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logger = logging.getLogger("polar_mcp_gateway")

DEFAULT_POLAR_API_BASE = "https://api.polar.sh"
DEFAULT_APIFY_API_BASE = "https://api.apify.com"
DEFAULT_ACTOR_SLUGS: dict[str, str] = {
    "audit_domain": "madeby_saint~domain-seo-tech-auditor",
    "ats_jobs": "madeby_saint~unified-ats-hiring-feed",
    "parse_document": "madeby_saint~document-to-markdown-json",
}
PUBLIC_PATHS: frozenset[str] = frozenset({"/", "/health", "/openapi.json", "/docs", "/redoc"})

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}"),
    re.compile(r"(?i)([?&](?:token|api_key|key)=)[^&\s]+"),
    re.compile(r"\bapify_api_[A-Za-z0-9_-]+\b"),
    re.compile(r"\bpolar_(?:oat|cl|lk)_[A-Za-z0-9_-]+\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
)


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Strip Bearer tokens, query tokens, Polar keys, and Apify keys from strings."""
    sanitized = str(text)
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            sanitized = sanitized.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups >= 1:
            sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


def _env_bool(environ: Mapping[str, str], key: str, default: bool = False) -> bool:
    raw = str(environ.get(key, "")).strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class GatewaySettings:
    """Runtime settings loaded from environment variables."""

    polar_organization_id: str = ""
    polar_api_base_url: str = DEFAULT_POLAR_API_BASE
    polar_dev_mode: bool = False
    polar_dev_api_key: str = ""
    polar_cache_ttl_sec: int = 60
    polar_increment_usage: int = 0
    apify_api_token: str = ""
    apify_api_base_url: str = DEFAULT_APIFY_API_BASE
    apify_timeout_sec: float = 90.0
    backend_mode: Literal["apify", "local"] = "apify"
    actor_slug_domain: str = DEFAULT_ACTOR_SLUGS["audit_domain"]
    actor_slug_ats: str = DEFAULT_ACTOR_SLUGS["ats_jobs"]
    actor_slug_document: str = DEFAULT_ACTOR_SLUGS["parse_document"]

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> GatewaySettings:
        env = environ if environ is not None else os.environ
        raw_backend = str(env.get("GATEWAY_BACKEND", "apify")).strip().lower()
        backend_mode: Literal["apify", "local"] = "local" if raw_backend == "local" else "apify"
        return cls(
            polar_organization_id=str(env.get("POLAR_ORGANIZATION_ID", "")).strip(),
            polar_api_base_url=str(env.get("POLAR_API_BASE_URL", DEFAULT_POLAR_API_BASE)).rstrip("/"),
            polar_dev_mode=_env_bool(env, "POLAR_DEV_MODE", default=False),
            polar_dev_api_key=str(env.get("POLAR_DEV_API_KEY", "")).strip(),
            polar_cache_ttl_sec=max(0, int(env.get("POLAR_CACHE_TTL_SEC", "60"))),
            polar_increment_usage=max(0, int(env.get("POLAR_INCREMENT_USAGE", "0"))),
            apify_api_token=str(env.get("APIFY_API_TOKEN", "")).strip(),
            apify_api_base_url=str(env.get("APIFY_API_BASE_URL", DEFAULT_APIFY_API_BASE)).rstrip("/"),
            apify_timeout_sec=max(5.0, float(env.get("APIFY_TIMEOUT_SEC", "90"))),
            backend_mode=backend_mode,
            actor_slug_domain=str(
                env.get("APIFY_ACTOR_DOMAIN", DEFAULT_ACTOR_SLUGS["audit_domain"])
            ).strip(),
            actor_slug_ats=str(
                env.get("APIFY_ACTOR_ATS", DEFAULT_ACTOR_SLUGS["ats_jobs"])
            ).strip(),
            actor_slug_document=str(
                env.get("APIFY_ACTOR_DOCUMENT", DEFAULT_ACTOR_SLUGS["parse_document"])
            ).strip(),
        )


@dataclass(frozen=True)
class AuthResult:
    """Result of validating an inbound customer Bearer / X-API-Key credential."""

    allowed: bool
    status_code: int = 200
    mode: str = "polar"
    display_key: str = ""
    customer_id: str | None = None
    error_code: str | None = None
    message: str = "OK"


class PolarLicenseValidator:
    """Validates customer API keys against Polar.sh License Key Validation API."""

    def __init__(
        self,
        settings: GatewaySettings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = http_client
        self._cache: dict[str, tuple[float, AuthResult]] = {}

    @staticmethod
    def extract_token(headers: Mapping[str, str]) -> str:
        """Read Bearer token from Authorization header or fallback X-API-Key header."""
        lowered = {k.lower(): v for k, v in headers.items()}
        auth_header = lowered.get("authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            return auth_header[7:].strip()
        return lowered.get("x-api-key", "").strip()

    @staticmethod
    def _hash_key(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    async def validate(self, token: str) -> AuthResult:
        """Validate a license key with Polar.sh (or local dev bypass when enabled)."""
        if self._settings.polar_dev_mode:
            expected = self._settings.polar_dev_api_key
            if expected and not hmac.compare_digest(token, expected):
                return AuthResult(
                    allowed=False,
                    status_code=401,
                    mode="dev_bypass",
                    error_code="INVALID_DEV_KEY",
                    message="Invalid development API key.",
                )
            return AuthResult(
                allowed=True,
                status_code=200,
                mode="dev_bypass",
                display_key="dev-****",
                message="Authorized via POLAR_DEV_MODE.",
            )

        if not token:
            return AuthResult(
                allowed=False,
                status_code=401,
                mode="polar",
                error_code="MISSING_API_KEY",
                message="Missing Authorization: Bearer <POLAR_LICENSE_KEY> header.",
            )

        if not self._settings.polar_organization_id:
            logger.error("POLAR_ORGANIZATION_ID is not configured while POLAR_DEV_MODE=false.")
            return AuthResult(
                allowed=False,
                status_code=503,
                mode="polar",
                error_code="AUTH_NOT_CONFIGURED",
                message="License validation service is not configured.",
            )

        key_hash = self._hash_key(token)
        now = time.monotonic()
        use_cache = (
            self._settings.polar_cache_ttl_sec > 0
            and self._settings.polar_increment_usage == 0
        )
        if use_cache:
            cached = self._cache.get(key_hash)
            if cached is not None and cached[0] > now:
                return cached[1]

        validate_url = f"{self._settings.polar_api_base_url}/v1/customer-portal/license-keys/validate"
        payload: dict[str, Any] = {
            "key": token,
            "organization_id": self._settings.polar_organization_id,
        }
        if self._settings.polar_increment_usage > 0:
            payload["increment_usage"] = self._settings.polar_increment_usage

        try:
            if self._external_client is not None:
                resp = await self._external_client.post(validate_url, json=payload, timeout=15.0)
            else:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.post(validate_url, json=payload)
        except httpx.HTTPError as exc:
            logger.warning("Polar validation request failed: %s", redact_secrets(str(exc), [token]))
            return AuthResult(
                allowed=False,
                status_code=503,
                mode="polar",
                error_code="POLAR_UNREACHABLE",
                message="Unable to verify license key with Polar.sh. Please retry.",
            )

        if resp.status_code in {401, 403, 404, 422}:
            return AuthResult(
                allowed=False,
                status_code=401,
                mode="polar",
                error_code="INVALID_LICENSE_KEY",
                message="License key is invalid, revoked, or exceeded its usage quota.",
            )

        if resp.status_code != 200:
            logger.warning(
                "Unexpected Polar status %d: %s",
                resp.status_code,
                redact_secrets(resp.text[:300], [token]),
            )
            return AuthResult(
                allowed=False,
                status_code=503,
                mode="polar",
                error_code="POLAR_UPSTREAM_ERROR",
                message="License validation service returned an unexpected status.",
            )

        data = resp.json()
        key_status = str(data.get("status", "")).lower()
        if key_status != "granted":
            return AuthResult(
                allowed=False,
                status_code=403,
                mode="polar",
                display_key=str(data.get("display_key") or ""),
                error_code="LICENSE_NOT_ACTIVE",
                message=f"License key status is '{key_status or 'inactive'}'.",
            )

        expires_at = data.get("expires_at")
        if isinstance(expires_at, str) and expires_at:
            try:
                parsed_expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                if parsed_expiry <= datetime.now(timezone.utc):
                    return AuthResult(
                        allowed=False,
                        status_code=403,
                        mode="polar",
                        display_key=str(data.get("display_key") or ""),
                        error_code="LICENSE_EXPIRED",
                        message="License key has expired.",
                    )
            except ValueError:
                pass

        limit_usage = data.get("limit_usage")
        usage = data.get("usage")
        if (
            isinstance(limit_usage, int)
            and isinstance(usage, int)
            and limit_usage > 0
            and usage > limit_usage
        ):
            return AuthResult(
                allowed=False,
                status_code=402,
                mode="polar",
                display_key=str(data.get("display_key") or ""),
                error_code="USAGE_LIMIT_EXCEEDED",
                message="License key usage quota exceeded.",
            )

        result = AuthResult(
            allowed=True,
            status_code=200,
            mode="polar",
            display_key=str(data.get("display_key") or ""),
            customer_id=str(data.get("customer_id") or "") or None,
            message="License key validated.",
        )
        if use_cache:
            self._cache[key_hash] = (now + self._settings.polar_cache_ttl_sec, result)
        return result


# ---- Request & Response Contracts ----


class AuditDomainRequest(BaseModel):
    """Input schema for POST /v1/audit-domain and MCP audit_domain tool."""

    domains: list[str] = Field(
        min_length=1,
        max_length=100,
        description="Public domain names or URLs to audit (e.g. ['stripe.com']).",
    )
    maxDomains: int = Field(default=10, ge=1, le=100)
    checkDns: bool = True
    checkSsl: bool = True
    checkRdap: bool = True
    checkAiReadiness: bool = True
    checkBrokenLinks: bool = True
    maxLinksToCheck: int = Field(default=5, ge=0, le=25)
    flatOutput: bool = True
    useApifyProxy: bool = False


class AtsJobsRequest(BaseModel):
    """Input schema for POST /v1/ats-jobs and MCP fetch_ats_jobs tool."""

    companies: list[str] = Field(
        min_length=1,
        max_length=50,
        description="Company targets ('greenhouse:intercom', 'ashby:ramp', board URL, or bare slug).",
    )
    outputMode: Literal["jobs", "company_summary", "both"] = "both"
    deltaMode: bool = False
    maxJobsPerCompany: int = Field(default=20, ge=1, le=500)
    maxTotalJobs: int = Field(default=100, ge=1, le=2000)
    titlePositive: list[str] = Field(default_factory=list)
    titleNegative: list[str] = Field(default_factory=list)
    postedWithinDays: int = Field(default=0, ge=0, le=365)
    includeDescription: bool = False
    verifyApplyLinks: bool = False
    useApifyProxy: bool = False


class ParseDocumentRequest(BaseModel):
    """Input schema for POST /v1/parse-document and MCP parse_document tool."""

    urls: list[str] = Field(
        min_length=1,
        max_length=25,
        description="Public HTTP(S) URLs to PDF, DOCX, PPTX, XLSX, CSV, or HTML documents.",
    )
    extractTables: bool = True
    chunkForRag: bool = True
    chunkSize: int = Field(default=1500, ge=200, le=10000)
    chunkOverlap: int = Field(default=200, ge=0, le=2000)
    maxPagesPerDocument: int = Field(default=100, ge=1, le=500)


class GatewayToolResponse(BaseModel):
    """Unified envelope returned by REST endpoints and MCP structured tools."""

    status: Literal["ok", "error"] = "ok"
    tool: str
    backend: str
    item_count: int = 0
    items: list[dict[str, Any]] = Field(default_factory=list)
    error_code: str | None = None
    message: str | None = None
    served_at: str


ActorRunner = Callable[[str, dict[str, Any]], Awaitable[list[dict[str, Any]]]]


class UpstreamGatewayError(RuntimeError):
    """Raised when forwarding to Apify or local execution fails."""

    def __init__(self, error_code: str, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code


class ActorGatewayDispatcher:
    """Dispatches tool calls to Apify Actors (default) or sibling local modules."""

    def __init__(
        self,
        settings: GatewaySettings,
        *,
        http_client: httpx.AsyncClient | None = None,
        custom_runner: ActorRunner | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = http_client
        self._custom_runner = custom_runner

    def actor_slug_for(self, tool_key: str) -> str:
        mapping = {
            "audit_domain": self._settings.actor_slug_domain,
            "ats_jobs": self._settings.actor_slug_ats,
            "parse_document": self._settings.actor_slug_document,
        }
        return mapping[tool_key]

    async def execute(self, tool_key: str, payload: dict[str, Any]) -> GatewayToolResponse:
        backend_label = "custom" if self._custom_runner is not None else self._settings.backend_mode
        try:
            if self._custom_runner is not None:
                items = await self._custom_runner(tool_key, payload)
            elif self._settings.backend_mode == "local":
                items = await self._run_local_module(tool_key, payload)
            else:
                items = await self._run_apify_actor(tool_key, payload)
        except UpstreamGatewayError as exc:
            return GatewayToolResponse(
                status="error",
                tool=tool_key,
                backend=backend_label,
                error_code=exc.error_code,
                message=redact_secrets(exc.message, [self._settings.apify_api_token]),
                served_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as exc:  # pragma: no cover - defensive catch
            logger.exception("Unhandled error running %s", tool_key)
            return GatewayToolResponse(
                status="error",
                tool=tool_key,
                backend=backend_label,
                error_code="GATEWAY_INTERNAL_ERROR",
                message=redact_secrets(f"Execution failed: {exc}", [self._settings.apify_api_token]),
                served_at=datetime.now(timezone.utc).isoformat(),
            )

        return GatewayToolResponse(
            status="ok",
            tool=tool_key,
            backend=backend_label,
            item_count=len(items),
            items=items,
            served_at=datetime.now(timezone.utc).isoformat(),
        )

    async def _run_apify_actor(self, tool_key: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        token = self._settings.apify_api_token
        if not token:
            raise UpstreamGatewayError(
                "APIFY_NOT_CONFIGURED",
                "Server APIFY_API_TOKEN environment variable is not configured.",
                status_code=503,
            )

        actor_slug = self.actor_slug_for(tool_key)
        url = (
            f"{self._settings.apify_api_base_url}/v2/acts/"
            f"{actor_slug}/run-sync-get-dataset-items"
        )
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        try:
            if self._external_client is not None:
                resp = await self._external_client.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self._settings.apify_timeout_sec,
                )
            else:
                async with httpx.AsyncClient(timeout=self._settings.apify_timeout_sec) as client:
                    resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise UpstreamGatewayError(
                "UPSTREAM_TIMEOUT",
                redact_secrets(f"Actor execution timed out: {exc}", [token]),
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise UpstreamGatewayError(
                "UPSTREAM_CONNECTION_ERROR",
                redact_secrets(f"Failed contacting Apify upstream: {exc}", [token]),
                status_code=502,
            ) from exc

        if resp.status_code >= 400:
            snippet = redact_secrets(resp.text[:300], [token])
            raise UpstreamGatewayError(
                f"APIFY_HTTP_{resp.status_code}",
                f"Upstream Actor returned HTTP {resp.status_code}: {snippet}",
                status_code=502,
            )

        body = resp.json()
        if isinstance(body, list):
            return [row for row in body if isinstance(row, dict)]
        if isinstance(body, dict):
            return [body]
        return []

    async def _run_local_module(self, tool_key: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """Optional local execution mode when repo sibling actor directories are mounted."""
        repo_root = Path(__file__).resolve().parents[2]
        actor_dirs = {
            "audit_domain": (repo_root / "actors" / "domain-seo-tech-auditor", "src.auditor", "audit_domain"),
            "ats_jobs": (repo_root / "actors" / "unified-ats-hiring-feed", "src.main", "run_ats_feed"),
            "parse_document": (repo_root / "actors" / "document-to-markdown-json", "src.parser", "parse_document_url"),
        }
        actor_dir, mod_name, fn_name = actor_dirs[tool_key]
        if not actor_dir.exists():
            raise UpstreamGatewayError(
                "LOCAL_MODULE_UNAVAILABLE",
                f"Local actor directory not found for '{tool_key}'. Set GATEWAY_BACKEND=apify.",
                status_code=503,
            )

        dir_str = str(actor_dir)
        if dir_str not in sys.path:
            sys.path.insert(0, dir_str)
        try:
            module = importlib.import_module(mod_name)
            fn = getattr(module, fn_name)
        except (ImportError, AttributeError) as exc:
            raise UpstreamGatewayError(
                "LOCAL_IMPORT_FAILED",
                f"Unable to load local module {mod_name}.{fn_name}: {exc}",
                status_code=503,
            ) from exc

        if tool_key == "audit_domain":
            results: list[dict[str, Any]] = []
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                for domain in payload.get("domains", [])[: payload.get("maxDomains", 10)]:
                    record = await fn(domain, client=client)
                    if isinstance(record, dict):
                        results.append(record)
            return results

        raise UpstreamGatewayError(
            "LOCAL_MODE_PARTIAL",
            f"Local direct execution for '{tool_key}' requires GATEWAY_BACKEND=apify or custom_runner.",
            status_code=501,
        )


# ---- MCP Server Construction ----


def _create_mcp_instance(server_name: str, description: str) -> Any:
    try:
        from mcp.server.mcpserver import MCPServer

        return MCPServer(name=server_name, title=server_name, description=description)
    except ImportError:  # pragma: no cover
        from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

        return FastMCP(server_name)


def _read_only_annotations(title: str) -> Any | None:
    try:
        from mcp.types import ToolAnnotations

        return ToolAnnotations(
            title=title,
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        )
    except ImportError:  # pragma: no cover
        return None


def build_mcp_server(dispatcher: ActorGatewayDispatcher) -> Any:
    """Create MCPServer registering all three zero-proxy B2B & RAG data tools."""
    mcp_server = _create_mcp_instance(
        server_name="b2b-gtm-rag-mcp-gateway",
        description=(
            "Hosted zero-proxy B2B intelligence & RAG document gateway: "
            "Domain GEO/SEO/Tech Auditor, Unified Multi-ATS Hiring Feed, and "
            "Universal PDF/Office-to-Markdown & RAG Chunker."
        ),
    )

    def _tool_kwargs(title: str) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"title": title, "structured_output": True}
        annotations = _read_only_annotations(title)
        if annotations is not None:
            kwargs["annotations"] = annotations
        return kwargs

    @mcp_server.tool(**_tool_kwargs("Audit Domain Tech Stack, DNS, SSL & GEO Readiness"))
    async def audit_domain(
        domains: list[str],
        check_dns: bool = True,
        check_ssl: bool = True,
        check_rdap: bool = True,
        check_ai_readiness: bool = True,
        flat_output: bool = True,
    ) -> GatewayToolResponse:
        """Audit domains for 151+ tech signatures, DNS/DMARC, SSL, RDAP, SEO, and /llms.txt."""
        req = AuditDomainRequest(
            domains=domains,
            checkDns=check_dns,
            checkSsl=check_ssl,
            checkRdap=check_rdap,
            checkAiReadiness=check_ai_readiness,
            flatOutput=flat_output,
        )
        return await dispatcher.execute("audit_domain", req.model_dump())

    @mcp_server.tool(**_tool_kwargs("Fetch Multi-ATS Hiring Feed & Account Velocity"))
    async def fetch_ats_jobs(
        companies: list[str],
        output_mode: Literal["jobs", "company_summary", "both"] = "both",
        title_positive: list[str] | None = None,
        title_negative: list[str] | None = None,
        posted_within_days: int = 0,
        delta_mode: bool = False,
    ) -> GatewayToolResponse:
        """Fetch live public ATS hiring data and account hiring velocity across zero-auth boards."""
        req = AtsJobsRequest(
            companies=companies,
            outputMode=output_mode,
            titlePositive=title_positive or [],
            titleNegative=title_negative or [],
            postedWithinDays=posted_within_days,
            deltaMode=delta_mode,
        )
        return await dispatcher.execute("ats_jobs", req.model_dump())

    @mcp_server.tool(**_tool_kwargs("Parse PDF/DOCX/PPTX/XLSX to Markdown, Tables & RAG Chunks"))
    async def parse_document(
        urls: list[str],
        extract_tables: bool = True,
        chunk_for_rag: bool = True,
        chunk_size: int = 1500,
        chunk_overlap: int = 200,
    ) -> GatewayToolResponse:
        """Convert public PDF, DOCX, PPTX, XLSX, CSV, or HTML URLs to Markdown, JSON tables, and chunks."""
        req = ParseDocumentRequest(
            urls=urls,
            extractTables=extract_tables,
            chunkForRag=chunk_for_rag,
            chunkSize=chunk_size,
            chunkOverlap=chunk_overlap,
        )
        return await dispatcher.execute("parse_document", req.model_dump())

    return mcp_server


def _build_streamable_http_subapp(mcp_server: Any) -> Any:
    kwargs: dict[str, Any] = {
        "streamable_http_path": "/mcp",
        "json_response": True,
        "stateless_http": True,
    }
    try:
        from mcp.server.transport_security import TransportSecuritySettings

        kwargs["transport_security"] = TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        )
    except ImportError:  # pragma: no cover
        pass
    return mcp_server.streamable_http_app(**kwargs)


# ---- FastAPI Application Factory ----


def create_app(
    *,
    settings: GatewaySettings | None = None,
    polar_client: httpx.AsyncClient | None = None,
    apify_client: httpx.AsyncClient | None = None,
    custom_runner: ActorRunner | None = None,
) -> FastAPI:
    """Build the FastAPI + Streamable HTTP /mcp application with Polar.sh license gating."""
    cfg = settings or GatewaySettings.from_env()
    validator = PolarLicenseValidator(cfg, http_client=polar_client)
    dispatcher = ActorGatewayDispatcher(
        cfg,
        http_client=apify_client,
        custom_runner=custom_runner,
    )
    mcp_server = build_mcp_server(dispatcher)
    mcp_subapp = _build_streamable_http_subapp(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title="B2B GTM & RAG MCP Gateway (Polar.sh)",
        description=(
            "Hosted FastAPI + Streamable HTTP /mcp wrapper for zero-proxy Apify Actors "
            "(Domain GEO Auditor, Multi-ATS Hiring Feed, Universal Document-to-Markdown)."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.validator = validator
    app.state.dispatcher = dispatcher
    app.state.mcp_server = mcp_server

    @app.middleware("http")
    async def polar_license_auth_middleware(request: Request, call_next: Any) -> Any:
        path = request.url.path.rstrip("/") or "/"
        if request.method == "OPTIONS" or path in PUBLIC_PATHS:
            return await call_next(request)

        if path.startswith("/v1/") or path == "/mcp" or path.startswith("/mcp/"):
            token = validator.extract_token(request.headers)
            auth = await validator.validate(token)
            if not auth.allowed:
                return JSONResponse(
                    status_code=auth.status_code,
                    content={
                        "status": "error",
                        "error_code": auth.error_code,
                        "message": auth.message,
                    },
                )
            request.state.polar_auth = auth

        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id", "MCP-Protocol-Version"],
    )

    @app.get("/")
    async def root() -> dict[str, Any]:
        return {
            "service": "b2b-gtm-rag-mcp-gateway",
            "version": "1.0.0",
            "auth_mode": "dev_bypass" if cfg.polar_dev_mode else "polar_license_key",
            "endpoints": {
                "health": "/health",
                "mcp": "/mcp",
                "audit_domain": "/v1/audit-domain",
                "ats_jobs": "/v1/ats-jobs",
                "parse_document": "/v1/parse-document",
            },
        }

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "auth_mode": "dev_bypass" if cfg.polar_dev_mode else "polar_license_key",
            "polar_org_configured": bool(cfg.polar_organization_id),
            "backend": cfg.backend_mode,
            "apify_configured": bool(cfg.apify_api_token),
            "actors": {
                "audit_domain": cfg.actor_slug_domain,
                "ats_jobs": cfg.actor_slug_ats,
                "parse_document": cfg.actor_slug_document,
            },
        }

    @app.post("/v1/audit-domain", response_model=GatewayToolResponse)
    async def v1_audit_domain(payload: AuditDomainRequest) -> JSONResponse:
        res = await dispatcher.execute("audit_domain", payload.model_dump())
        code = 200 if res.status == "ok" else 502
        return JSONResponse(status_code=code, content=res.model_dump())

    @app.post("/v1/ats-jobs", response_model=GatewayToolResponse)
    async def v1_ats_jobs(payload: AtsJobsRequest) -> JSONResponse:
        res = await dispatcher.execute("ats_jobs", payload.model_dump())
        code = 200 if res.status == "ok" else 502
        return JSONResponse(status_code=code, content=res.model_dump())

    @app.post("/v1/parse-document", response_model=GatewayToolResponse)
    async def v1_parse_document(payload: ParseDocumentRequest) -> JSONResponse:
        res = await dispatcher.execute("parse_document", payload.model_dump())
        code = 200 if res.status == "ok" else 502
        return JSONResponse(status_code=code, content=res.model_dump())

    # Mount Streamable HTTP MCP sub-app last so POST /mcp serves without 307 redirects
    app.mount("/", mcp_subapp)
    return app


app = create_app()
