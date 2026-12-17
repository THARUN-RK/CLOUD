# CloudSentry AI — Universal Multi-Cloud Architecture

## 1. Supported Platforms & Providers
CloudSentry AI uses a provider-independent `CloudProviderAdapter` interface (`backend/app/providers/base.py`) with 9 dedicated adapters:
- **Cloud Providers**: `AWSAdapter` (`aws`), `GCPAdapter` (`gcp`), `AzureAdapter` (`azure`)
- **Application Hosting**: `RenderAdapter` (`render`), `VercelAdapter` (`vercel`), `NetlifyAdapter` (`netlify`), `RailwayAdapter` (`railway`), `FlyIOAdapter` (`flyio`), `DigitalOceanAdapter` (`digitalocean`)
- **Infrastructure & Containers**: Linux servers, Docker hosts, Kubernetes pods, and On-Premise nodes via universal agents.

## 2. Two Monitoring Methods
1. **External Agentless Monitoring (`backend/app/services/prober.py`)**:
   - Probes public `/health` endpoints across any cloud/hosting platform.
   - Collects availability, HTTP status, response time, DNS resolution (`socket.getaddrinfo`), SSL certificate expiration days, endpoint failures, and rolling uptime percentage.
   - Distinguishes `SLEEPING/COLD_START` from `UNREACHABLE` on spin-down tiers.
2. **Internal Agent-Based & OTel Monitoring**:
   - **Python / Linux / Docker Agent**: `agents/python/cloudsentry_agent.py` (uses `psutil` + optional Docker SDK).
   - **Node.js Agent**: `agents/nodejs/cloudsentry_agent.mjs` (zero-dependency middleware + `os` metrics).
   - **OpenTelemetry OTLP/HTTP JSON**: `POST /api/v1/nodes/{node_id}/otel` (authenticated via `X-Node-Key`).

## 3. Cloud Account Integrations & Security
- Credentials are encrypted at rest using **Fernet (AES + HMAC)** in `cloud_integrations.encrypted_credentials` (`backend/app/core/security.py`).
- Secrets are never logged or returned in API responses.
- Every provider exposes explicit least-privilege permissions and reports `CONNECTED`, `NOT_CONNECTED`, `NOT_TESTED`, or `ERROR` honestly.

## 4. Universal Dashboard & Multi-Cloud Self-Healing
- **Overview (`frontend/src/pages/OverviewPage.tsx`)**: Filters by Cloud Provider, Platform, Application, Environment, and Status; displays `Unavailable` when a provider does not expose a metric rather than fabricating values.
- **Self-Healing (`backend/app/services/recovery_service.py`)**: Requires `operator`/`admin` approval, DB allowlist, cooldown, and audit logs; explicitly rejects unsupported restart targets (e.g., Vercel/Netlify serverless).
