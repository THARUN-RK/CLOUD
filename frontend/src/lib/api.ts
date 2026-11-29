import type {
  AnomalyEvent,
  AnomalyStatistics,
  AuditLogEntry,
  FailureInjection,
  HybridSummary,
  IncidentItem,
  MetricItem,
  NodeItem,
  OptimizationRecommendation,
  RecoveryAction,
  Role,
  User,
} from '../types/api'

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

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAccessToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const resp = await fetch(path, { ...options, headers })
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
  return resp.json() as Promise<T>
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
  registerNode: (payload: { name: string; hostname: string; environment: 'local' | 'aws'; is_simulated: boolean }) =>
    request<{ node: NodeItem; api_key: string }>('/api/v1/nodes/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getLatestMetrics: (nodeId?: string) =>
    request<MetricItem[]>(nodeId ? `/api/v1/metrics/latest?node_id=${nodeId}` : '/api/v1/metrics/latest'),
  getMetricHistory: (nodeId: string, limit = 60) =>
    request<MetricItem[]>(`/api/v1/metrics/history?node_id=${nodeId}&limit=${limit}`),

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

  // Self-Healing Recovery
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

  // Failure Injections & Audit
  getFailureInjections: () => request<FailureInjection[]>('/api/v1/failures/injections'),
  getAuditLogs: (limit = 50) => request<AuditLogEntry[]>(`/api/v1/audit?limit=${limit}`),
}
