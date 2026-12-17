export type Role = 'admin' | 'operator' | 'viewer'

export interface User {
  id: string
  email: string
  username: string
  role: Role
  is_active: boolean
  created_at: string
}

export interface NodeItem {
  id: string
  name: string
  hostname: string
  ip_address: string | null
  environment: string
  cloud_provider: string
  platform: string
  application_name: string | null
  region: string | null
  monitoring_method: string
  integration_id: string | null
  external_resource_id: string | null
  node_type: string
  service_url: string | null
  health_url: string | null
  render_service_id: string | null
  description: string | null
  is_paused: boolean
  owner_id: string | null
  probe_interval_seconds: number
  probe_status: string
  app_state: 'ONLINE' | 'OFFLINE' | 'SLEEPING / COLD START' | 'DEGRADED' | 'UNKNOWN' | string
  telemetry_status: 'ACTIVE' | 'STALE' | 'NOT_INSTALLED' | string
  last_probe_at: string | null
  last_success_probe_at: string | null
  last_failure_probe_at: string | null
  last_telemetry_at: string | null
  consecutive_failures: number
  ssl_expiry_days: number | null
  dns_resolved: boolean | null
  uptime_percent: number | null
  is_simulated: boolean
  status: string
  os_info: string | null
  cpu_cores: number | null
  memory_total_mb: number | null
  disk_total_gb: number | null
  last_seen_at: string | null
  created_at: string
}

export interface ProviderCapabilities {
  provider: string
  display_name: string
  category: string
  supports_discovery: boolean
  supports_metrics: boolean
  supports_restart: boolean
  auth_methods: string[]
  least_privilege_permissions: string[]
}

export interface CloudIntegration {
  id: string
  name: string
  provider: string
  auth_method: string
  status: 'CONNECTED' | 'NOT_CONNECTED' | 'NOT_TESTED' | 'ERROR'
  permissions_summary: Record<string, unknown> | null
  last_checked_at: string | null
  last_error: string | null
  created_at: string
  updated_at: string
}

export interface AllowlistItem {
  id: string
  service_id: string
  service_name: string
  health_url: string | null
  is_active: boolean
  created_at: string
}

export interface MetricItem {
  id: string
  node_id: string
  cpu_percent: number
  memory_percent: number
  disk_percent: number
  net_rx_bytes: number
  net_tx_bytes: number
  uptime_seconds: number
  app_latency_ms: number | null
  error_rate: number
  request_count?: number
  http_status?: number | null
  ssl_expiry_days?: number | null
  dns_ok?: boolean | null
  availability?: number | null
  metric_availability?: Record<string, boolean> | null
  source: string
  container_restarts: number
  container_health: Record<string, unknown> | null
  is_simulated: boolean
  recorded_at: string
  created_at: string
}

export interface AnomalyEvent {
  id: string
  node_id: string
  metric_id: string | null
  detector: string
  anomaly_score: number
  severity: string
  is_anomaly: boolean
  details: Record<string, unknown> | null
  is_simulated: boolean
  detected_at: string
  created_at: string
}

export interface AnomalyStatistics {
  total_events: number
  total_anomalies: number
  anomaly_rate: number
  by_severity: Record<string, number>
  avg_score: number | null
}

export interface IncidentTimelineItem {
  id: string
  incident_id: string
  actor_id: string | null
  event_type: string
  message: string
  metadata_json: Record<string, unknown> | null
  created_at: string
}

export interface IncidentItem {
  id: string
  node_id: string
  title: string
  description: string | null
  status: 'open' | 'acknowledged' | 'resolved'
  severity: string
  root_cause_rule: string | null
  root_cause_confidence: number | null
  root_cause_evidence: Record<string, unknown> | null
  acknowledged_by: string | null
  resolved_by: string | null
  acknowledged_at: string | null
  resolved_at: string | null
  created_at: string
  updated_at: string
  timeline?: IncidentTimelineItem[]
}

export interface RecoveryAction {
  id: string
  incident_id: string | null
  node_id: string
  target_container: string
  action_type: string
  status: 'proposed' | 'pending_approval' | 'approved' | 'executing' | 'verified' | 'failed'
  proposed_by: string | null
  approved_by: string | null
  retry_count: number
  duration_ms: number | null
  result_message: string | null
  is_simulated: boolean
  created_at: string
  updated_at: string
}

export interface NodeUtilization {
  node_id: string
  node_name: string
  environment: 'local' | 'aws'
  is_simulated: boolean
  sample_count: number
  avg_cpu_percent: number | null
  max_cpu_percent: number | null
  avg_memory_percent: number | null
  max_memory_percent: number | null
  avg_disk_percent: number | null
  is_idle: boolean
  aws_verification_status?: string
}

export interface HybridSummary {
  local_count: number
  external_count?: number
  aws_count: number
  external_note?: string
  aws_verification_note: string
  local_nodes: NodeUtilization[]
  external_nodes?: NodeUtilization[]
  aws_nodes: NodeUtilization[]
}

export interface OptimizationRecommendation {
  id: string
  node_id: string
  category: string
  title: string
  description: string
  estimated_monthly_savings_usd: number
  assumed_pricing_note: string
  is_simulated: boolean
  status: 'open' | 'dismissed' | 'applied'
  created_at: string
}

export interface FailureInjection {
  id: string
  node_id: string | null
  injection_type: string
  target_container: string
  parameters: Record<string, unknown> | null
  is_simulated: boolean
  started_at: string
  ended_at: string | null
}

export interface AuditLogEntry {
  id: string
  user_id: string | null
  action: string
  resource_type: string | null
  resource_id: string | null
  method: string
  path: string
  status_code: number
  ip_address: string | null
  details: Record<string, unknown> | null
  created_at: string
}
