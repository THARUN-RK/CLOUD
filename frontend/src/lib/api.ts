import type {
  AllowlistItem,
  AnomalyEvent,
  AnomalyStatistics,
  AuditLogEntry,
  CloudIntegration,
  FailureInjection,
  HybridSummary,
  IncidentItem,
  MetricItem,
  NodeItem,
  OptimizationRecommendation,
  ProviderCapabilities,
  RecoveryAction,
  Role,
  User,
} from '../types/api'

export const API_BASE_URL = ((import.meta.env.VITE_API_URL as string | undefined) || '').replace(/\/+$/, '')

export function getWsBaseUrl(): string {
  if (API_BASE_URL) {
    return API_BASE_URL.replace(/^https:\/\//i, 'wss://').replace(/^http:\/\//i, 'ws://')
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}`
}

const TOKEN_KEY = 'cloudsentry_access_token'
const REFRESH_KEY = 'cloudsentry_refresh_token'

export function getAccessToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setTokens(access: string, refresh: string): void {
  localStorage.setItem(TOKEN_KEY, access)
  localStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

type WakingListener = (waking: boolean) => void
const wakingListeners = new Set<WakingListener>()

export function subscribeBackendWaking(listener: WakingListener): () => void {
  wakingListeners.add(listener)
  return () => {
    wakingListeners.delete(listener)
  }
}

function notifyWaking(waking: boolean) {
  wakingListeners.forEach((fn) => fn(waking))
}

async function tryRefreshTokens(): Promise<boolean> {
  const refresh = localStorage.getItem(REFRESH_KEY)
  if (!refresh) return false
  try {
    const resp = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!resp.ok) return false
    const data = (await resp.json()) as { access_token: string; refresh_token: string }
    setTokens(data.access_token, data.refresh_token)
    return true
  } catch {
    return false
  }
}

async function request<T>(path: string, options: RequestInit = {}, retries = 2, allowRefresh = true): Promise<T> {
  const token = getAccessToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  for (let attempt = 0; attempt <= retries; attempt++) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 15000)
    try {
      const resp = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers,
        signal: controller.signal,
      })
      clearTimeout(timer)
      if (resp.status === 502 || resp.status === 503 || resp.status === 504) {
        notifyWaking(true)
        if (attempt < retries) {
          await new Promise((r) => setTimeout(r, 3000))
          continue
        }
        throw new Error('Backend waking up (Render cold start), please retry shortly.')
      }
      notifyWaking(false)
      if (resp.status === 401 && allowRefresh && !path.startsWith('/api/v1/auth/')) {
        const refreshed = await tryRefreshTokens()
        if (refreshed) {
          return request<T>(path, options, retries, false)
        }
        clearTokens()
        window.location.reload()
        throw new Error('Session expired. Please sign in again.')
      }
      if (!resp.ok) {
        let detail = `HTTP ${resp.status}`
        try {
          const errBody = await resp.json()
          if (errBody?.detail) detail = String(errBody.detail)
        } catch {
          // ignore non-json error body
        }
        throw new Error(detail)
      }
      if (resp.status === 204) {
        return undefined as T
      }
      return resp.json() as Promise<T>
    } catch (err) {
      clearTimeout(timer)
      const isTimeoutOrNetwork =
        err instanceof TypeError || (err instanceof DOMException && err.name === 'AbortError')
      if (isTimeoutOrNetwork) {
        notifyWaking(true)
        if (attempt < retries) {
          await new Promise((r) => setTimeout(r, 3000))
          continue
        }
        throw new Error('Backend waking up (Render cold start), retrying...')
      }
      throw err
    }
  }
  throw new Error('Backend unreachable')
}

export async function pingBackendHealth(): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE_URL}/health`)
    if (resp.ok) {
      notifyWaking(false)
      return true
    }
    notifyWaking(true)
    return false
  } catch {
    notifyWaking(true)
    return false
  }
}

export const api = {
  // Auth
  login: (username_or_email: string, password: string) =>
    request<{ access_token: string; refresh_token: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username_or_email, password }),
    }),
  register: (email: string, username: string, password: string) =>
    request<User>('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, username, password }),
    }),
  me: () => request<User>('/api/v1/auth/me'),
  listUsers: () => request<User[]>('/api/v1/auth/users'),
  updateUserRole: (userId: string, role: Role) =>
    request<User>(`/api/v1/auth/users/${userId}/role`, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    }),

  // Nodes & Metrics
  getNodes: () => request<NodeItem[]>('/api/v1/nodes'),
  registerNode: (payload: {
    name: string
    hostname: string
    environment: string
    cloud_provider?: string
    platform?: string
    application_name?: string | null
    monitoring_method?: 'agentless' | 'agent' | 'both'
    node_type: string
    service_url?: string | null
    health_url?: string | null
    render_service_id?: string | null
    description?: string | null
    probe_interval_seconds?: number
    is_simulated: boolean
  }) =>
    request<{ node: NodeItem; api_key: string }>('/api/v1/nodes/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateNode: (
    nodeId: string,
    payload: {
      name?: string
      hostname?: string
      environment?: string
      cloud_provider?: string
      platform?: string
      application_name?: string | null
      monitoring_method?: 'agentless' | 'agent' | 'both'
      service_url?: string | null
      health_url?: string | null
      render_service_id?: string | null
      description?: string | null
      probe_interval_seconds?: number
    },
  ) =>
    request<NodeItem>(`/api/v1/nodes/${nodeId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteNode: (nodeId: string) =>
    request<void>(`/api/v1/nodes/${nodeId}`, { method: 'DELETE' }),
  pauseNode: (nodeId: string) =>
    request<NodeItem>(`/api/v1/nodes/${nodeId}/pause`, { method: 'POST' }),
  resumeNode: (nodeId: string) =>
    request<NodeItem>(`/api/v1/nodes/${nodeId}/resume`, { method: 'POST' }),
  probeNode: (nodeId: string) =>
    request<Record<string, unknown>>(`/api/v1/nodes/${nodeId}/probe`, { method: 'POST' }),
  getNodeHealthChecks: (nodeId: string, limit = 50) =>
    request<MetricItem[]>(`/api/v1/nodes/${nodeId}/health-checks?limit=${limit}`),
  getLatestMetrics: (nodeId?: string) =>
    request<MetricItem[]>(nodeId ? `/api/v1/metrics/latest?node_id=${nodeId}` : '/api/v1/metrics/latest'),
  getMetricHistory: (nodeId: string, limit = 60, source?: 'probe' | 'agent' | string) =>
    request<MetricItem[]>(
      `/api/v1/metrics/history?node_id=${nodeId}&limit=${limit}${source ? `&source=${encodeURIComponent(source)}` : ''}`,
    ),

  // Anomaly Detection
  analyzeAnomaly: (node_id: string, window_size = 10) =>
    request<{
      anomaly: AnomalyEvent
      z_score_anomaly: boolean
      z_score_max: number
      incident_created: boolean
      incident_id: string | null
    }>('/api/v1/anomaly/analyze', {
      method: 'POST',
      body: JSON.stringify({ node_id, window_size }),
    }),
  getAnomalyHistory: (limit = 100) => request<AnomalyEvent[]>(`/api/v1/anomaly/history?limit=${limit}`),
  getAnomalyStats: () => request<AnomalyStatistics>('/api/v1/anomaly/statistics'),

  // Incidents & RCA
  getIncidents: () => request<IncidentItem[]>('/api/v1/incidents'),
  getIncidentDetail: (id: string) => request<IncidentItem>(`/api/v1/incidents/${id}`),
  analyzeRca: (id: string) =>
    request<{
      incident_id: string
      rule_id: string
      rule_name: string
      rule_match_score: number
      score_type: string
      evidence: Record<string, unknown>
      recommended_action: string
    }>(`/api/v1/incidents/${id}/analyze-rca`, { method: 'POST' }),
  acknowledgeIncident: (id: string, note?: string) =>
    request<IncidentItem>(`/api/v1/incidents/${id}/acknowledge`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),
  resolveIncident: (id: string, note?: string) =>
    request<IncidentItem>(`/api/v1/incidents/${id}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),

  // Self-Healing Recovery & Allowlist
  getAllowlist: () => request<AllowlistItem[]>('/api/v1/recovery/allowlist'),
  addToAllowlist: (payload: { service_id: string; service_name: string; health_url?: string | null }) =>
    request<AllowlistItem>('/api/v1/recovery/allowlist', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getRecoveryActions: () => request<RecoveryAction[]>('/api/v1/recovery'),
  proposeRecovery: (payload: { node_id: string; incident_id?: string | null; target_container: string }) =>
    request<RecoveryAction>('/api/v1/recovery/propose', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submitRecovery: (id: string) => request<RecoveryAction>(`/api/v1/recovery/${id}/submit`, { method: 'POST' }),
  approveRecovery: (id: string) => request<RecoveryAction>(`/api/v1/recovery/${id}/approve`, { method: 'POST' }),
  executeRecovery: (id: string) => request<RecoveryAction>(`/api/v1/recovery/${id}/execute`, { method: 'POST' }),

  // Optimization & Hybrid
  getHybridSummary: () => request<HybridSummary>('/api/v1/optimization/hybrid-summary'),
  getPricing: () => request<Record<string, unknown>>('/api/v1/optimization/pricing'),
  getRecommendations: () => request<OptimizationRecommendation[]>('/api/v1/optimization/recommendations'),
  analyzeOptimization: (node_id: string) =>
    request<OptimizationRecommendation[]>('/api/v1/optimization/analyze', {
      method: 'POST',
      body: JSON.stringify({ node_id, window_size: 50 }),
    }),
  updateRecommendationStatus: (id: string, status: 'open' | 'dismissed' | 'applied') =>
    request<OptimizationRecommendation>(`/api/v1/optimization/recommendations/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  // Cloud Integrations
  getProviders: () => request<ProviderCapabilities[]>('/api/v1/integrations/providers'),
  getIntegrations: () => request<CloudIntegration[]>('/api/v1/integrations'),
  createIntegration: (payload: {
    name: string
    provider: string
    auth_method: string
    credentials: Record<string, string>
  }) =>
    request<CloudIntegration>('/api/v1/integrations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  testIntegration: (id: string) =>
    request<CloudIntegration>(`/api/v1/integrations/${id}/test`, { method: 'POST' }),
  discoverIntegration: (id: string) =>
    request<{ discovered: Array<{ resource_id: string; name: string; platform: string; health_url?: string; status: string }> }>(
      `/api/v1/integrations/${id}/discover`,
      { method: 'POST' },
    ),
  deleteIntegration: (id: string) =>
    request<void>(`/api/v1/integrations/${id}`, { method: 'DELETE' }),

  // Failure Injections & Audit
  getFailureInjections: () => request<FailureInjection[]>('/api/v1/failures/injections'),
  getAuditLogs: (limit = 50) => request<AuditLogEntry[]>(`/api/v1/audit?limit=${limit}`),
}
