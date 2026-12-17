import { useCallback, useEffect, useState } from 'react'
import { Activity, AlertOctagon, CheckCircle2, Cpu, Eye, Globe, HardDrive, Pause, Play, Radio, Search, Server, Trash2 } from 'lucide-react'
import { api, getAccessToken, getWsBaseUrl } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { IncidentItem, MetricItem, NodeItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, ProbeStatusBadge, SectionHeader, SeverityBadge, StatusBadge } from '../components/Badges'

export function OverviewPage({ onOpenService }: { onOpenService?: (nodeId: string) => void }) {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [latest, setLatest] = useState<MetricItem[]>([])
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [wsConnected, setWsConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [providerFilter, setProviderFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [envFilter, setEnvFilter] = useState('all')

  const loadAll = useCallback(() => {
    Promise.all([api.getNodes(), api.getLatestMetrics(), api.getIncidents()])
      .then(([n, m, inc]) => {
        setNodes(n)
        setLatest(m)
        setIncidents(inc)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load services overview'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  // Incremental multi-service WebSocket updates (update only the changed service)
  useEffect(() => {
    const token = getAccessToken()
    if (!token) return
    const ws = new WebSocket(`${getWsBaseUrl()}/api/v1/ws/metrics?token=${encodeURIComponent(token)}`)
    ws.onopen = () => setWsConnected(true)
    ws.onclose = () => setWsConnected(false)
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data)
        if (msg.event === 'probe_updated' && msg.data?.node_id) {
          const d = msg.data
          setNodes((prev) =>
            prev.map((n) =>
              n.id === d.node_id
                ? {
                    ...n,
                    probe_status: d.probe_status ?? n.probe_status,
                    app_state: d.app_state ?? n.app_state,
                    is_paused: d.is_paused ?? n.is_paused,
                    uptime_percent: d.uptime_percent ?? n.uptime_percent,
                    last_probe_at: new Date().toISOString(),
                    last_success_probe_at: d.last_success_probe_at ?? n.last_success_probe_at,
                    last_failure_probe_at: d.last_failure_probe_at ?? n.last_failure_probe_at,
                  }
                : n,
            ),
          )
        } else if (msg.event === 'metric_ingested' && msg.data?.node_id) {
          const m = msg.data as MetricItem
          setLatest((prev) => {
            const exists = prev.some((item) => item.node_id === m.node_id)
            return exists ? prev.map((item) => (item.node_id === m.node_id ? m : item)) : [m, ...prev]
          })
          setNodes((prev) =>
            prev.map((n) =>
              n.id === m.node_id
                ? {
                    ...n,
                    last_telemetry_at: m.source !== 'probe' ? m.recorded_at : n.last_telemetry_at,
                    telemetry_status: m.source !== 'probe' ? 'ACTIVE' : n.telemetry_status,
                  }
                : n,
            ),
          )
        } else if (msg.event === 'anomaly_detected') {
          api.getIncidents().then(setIncidents).catch(() => {})
        }
      } catch {
        // ignore malformed frames
      }
    }
    return () => ws.close()
  }, [])

  const handleManualProbe = async (nodeId: string) => {
    setError(null)
    try {
      await api.probeNode(nodeId)
      loadAll()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Manual probe failed')
    }
  }

  const handleTogglePause = async (node: NodeItem) => {
    setError(null)
    try {
      const updated = node.is_paused ? await api.resumeNode(node.id) : await api.pauseNode(node.id)
      setNodes((prev) => prev.map((n) => (n.id === node.id ? updated : n)))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to toggle monitoring')
    }
  }

  const handleDelete = async (node: NodeItem) => {
    if (!window.confirm(`Delete service "${node.name}" and its monitoring history?`)) return
    setError(null)
    try {
      await api.deleteNode(node.id)
      setNodes((prev) => prev.filter((n) => n.id !== node.id))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete service')
    }
  }

  if (loading) return <LoadingCard />

  const q = searchQuery.trim().toLowerCase()
  const filteredNodes = nodes.filter((n) => {
    if (q && !n.name.toLowerCase().includes(q) && !(n.service_url || '').toLowerCase().includes(q) && !(n.health_url || '').toLowerCase().includes(q)) {
      return false
    }
    if (providerFilter !== 'all' && n.cloud_provider !== providerFilter) return false
    if (envFilter !== 'all' && n.environment !== envFilter) return false
    if (statusFilter !== 'all' && (n.is_paused ? 'PAUSED' : n.app_state || n.probe_status) !== statusFilter) return false
    return true
  })

  const filteredNodeIds = new Set(filteredNodes.map((n) => n.id))
  const filteredMetrics = latest.filter((m) => filteredNodeIds.has(m.node_id))

  const healthyCount = filteredNodes.filter((n) => !n.is_paused && (n.app_state === 'HEALTHY' || n.probe_status === 'HEALTHY')).length
  const offlineCount = filteredNodes.filter((n) => !n.is_paused && (n.app_state === 'OFFLINE' || n.probe_status === 'UNREACHABLE')).length
  const unhealthyCount = filteredNodes.filter(
    (n) => !n.is_paused && ['DEGRADED', 'UNHEALTHY', 'SLEEPING / COLD_START'].includes(n.app_state || n.probe_status),
  ).length

  const latMetrics = filteredMetrics.filter((m) => m.app_latency_ms != null)
  const uptimeNodes = filteredNodes.filter((n) => n.uptime_percent != null)
  const avgLatency = latMetrics.length ? `${(latMetrics.reduce((s, m) => s + (m.app_latency_ms || 0), 0) / latMetrics.length).toFixed(1)} ms` : 'Unavailable'
  const overallUptime = uptimeNodes.length ? `${(uptimeNodes.reduce((s, n) => s + (n.uptime_percent || 0), 0) / uptimeNodes.length).toFixed(2)}%` : 'Unavailable'
  const activeIncidents = incidents.filter((i) => i.status !== 'resolved' && filteredNodeIds.has(i.node_id)).length

  const unique = (arr: string[]) => Array.from(new Set(arr)).sort()

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Multi-Service Overview"
        subtitle="Centralized real-time monitoring across all registered web services"
        right={
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
              wsConnected
                ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                : 'border-slate-700 bg-slate-800 text-slate-400'
            }`}
          >
            <Radio className="h-3.5 w-3.5" /> {wsConnected ? 'WS Live' : 'WS Reconnecting'}
          </span>
        }
      />

      {error && <ErrorBanner message={error} />}

      {/* Filters */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-[#111827] p-4 sm:grid-cols-4">
        <div className="relative">
          <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            placeholder="Search services or URLs..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 pl-8 pr-2.5 py-1.5 text-xs text-white"
          />
        </div>
        <select value={providerFilter} onChange={(e) => setProviderFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Providers</option>
          {unique(nodes.map((n) => n.cloud_provider)).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Statuses</option>
          {unique(nodes.map((n) => (n.is_paused ? 'PAUSED' : n.app_state || n.probe_status))).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={envFilter} onChange={(e) => setEnvFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Environments</option>
          {unique(nodes.map((n) => n.environment)).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Total Services</span><Server className="h-4 w-4 text-sky-400" /></div>
          <p className="mt-2 text-2xl font-bold text-white">{filteredNodes.length}</p>
          <p className="text-[11px] text-slate-500">Registered web apps</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Healthy</span><CheckCircle2 className="h-4 w-4 text-emerald-400" /></div>
          <p className="mt-2 text-2xl font-bold text-emerald-400">{healthyCount}</p>
          <p className="text-[11px] text-slate-500">2xx probe status</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Unhealthy / Cold</span><Cpu className="h-4 w-4 text-amber-400" /></div>
          <p className="mt-2 text-2xl font-bold text-amber-300">{unhealthyCount}</p>
          <p className="text-[11px] text-slate-500">{offlineCount} offline</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Avg Latency</span><Globe className="h-4 w-4 text-sky-400" /></div>
          <p className="mt-2 text-xl font-bold text-white">{avgLatency}</p>
          <p className="text-[11px] text-slate-500">Across reporting services</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Overall Uptime</span><CheckCircle2 className="h-4 w-4 text-teal-400" /></div>
          <p className="mt-2 text-xl font-bold text-white">{overallUptime}</p>
          <p className="text-[11px] text-slate-500">External probe SLA</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Active Incidents</span><AlertOctagon className="h-4 w-4 text-rose-400" /></div>
          <p className="mt-2 text-2xl font-bold text-white">{activeIncidents}</p>
          <p className="text-[11px] text-slate-500">Open / acknowledged</p>
        </div>
      </div>

      {/* Monitored Services Table */}
      <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-white">
          <HardDrive className="h-4 w-4 text-sky-400" /> Monitored Web Services
        </h2>
        {filteredNodes.length === 0 ? (
          <EmptyState title="No services match filters" subtitle="Click Add Service in Infrastructure or adjust filters above." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2">Service Name</th>
                  <th className="px-3 py-2">Provider</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Latency</th>
                  <th className="px-3 py-2">Uptime</th>
                  <th className="px-3 py-2">Last Checked</th>
                  <th className="px-3 py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {filteredNodes.map((n) => {
                  const m = latest.find((item) => item.node_id === n.id)
                  return (
                    <tr key={n.id} className="hover:bg-slate-900/50">
                      <td className="px-3 py-3 font-medium text-white">
                        <button
                          onClick={() => onOpenService?.(n.id)}
                          className="text-left font-semibold text-white hover:text-sky-300"
                        >
                          {n.name}
                        </button>
                        <div className="text-[11px] text-slate-500">{n.service_url || n.health_url || n.hostname}</div>
                      </td>
                      <td className="px-3 py-3">
                        <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-sky-300">{n.cloud_provider}</span>{' '}
                        <span className="text-slate-500">{n.environment}</span>
                      </td>
                      <td className="px-3 py-3">
                        {n.is_paused ? (
                          <span className="rounded-full border border-slate-600 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">PAUSED</span>
                        ) : (
                          <ProbeStatusBadge probeStatus={n.app_state || n.probe_status} />
                        )}
                      </td>
                      <td className="px-3 py-3 text-slate-300">
                        {m?.app_latency_ms != null ? `${m.app_latency_ms} ms` : '—'}
                      </td>
                      <td className="px-3 py-3 text-slate-300">
                        {n.uptime_percent != null ? `${n.uptime_percent}%` : '—'}
                      </td>
                      <td className="px-3 py-3 text-slate-400">
                        {n.last_probe_at ? new Date(n.last_probe_at).toLocaleTimeString() : 'Never'}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <button
                            onClick={() => onOpenService?.(n.id)}
                            title="View Service Details"
                            className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
                          >
                            <Eye className="h-3 w-3" /> Details
                          </button>
                          {canOperate && (
                            <>
                              <button
                                onClick={() => handleTogglePause(n)}
                                title={n.is_paused ? 'Resume monitoring' : 'Pause monitoring'}
                                className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] text-amber-300 hover:bg-slate-700"
                              >
                                {n.is_paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
                              </button>
                              {n.health_url && !n.is_paused && (
                                <button
                                  onClick={() => handleManualProbe(n.id)}
                                  title="Manual Health Check"
                                  className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] text-sky-300 hover:bg-slate-700"
                                >
                                  <Activity className="h-3 w-3" />
                                </button>
                              )}
                              <button
                                onClick={() => handleDelete(n)}
                                title="Delete service"
                                className="inline-flex items-center gap-1 rounded bg-rose-950/60 px-2 py-1 text-[11px] text-rose-300 hover:bg-rose-900/60"
                              >
                                <Trash2 className="h-3 w-3" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Recent Incidents */}
      <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-white">
          <Activity className="h-4 w-4 text-rose-400" /> Recent Incidents
        </h2>
        {incidents.length === 0 ? (
          <EmptyState title="No incidents recorded" subtitle="Incidents appear automatically when anomalies are detected." />
        ) : (
          <div className="space-y-2">
            {incidents.slice(0, 5).map((inc) => (
              <div key={inc.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <div>
                  <p className="text-sm font-medium text-white">{inc.title}</p>
                  <p className="text-xs text-slate-400">
                    Rule: {inc.root_cause_rule || 'pending RCA'} · {inc.description || ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <SeverityBadge severity={inc.severity} />
                  <StatusBadge status={inc.status} />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
