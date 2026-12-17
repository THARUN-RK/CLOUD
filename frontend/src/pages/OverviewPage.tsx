import { useEffect, useState } from 'react'
import { Activity, AlertOctagon, CheckCircle2, Cloud, Cpu, Globe, HardDrive, Server } from 'lucide-react'
import { api } from '../lib/api'
import type { AnomalyEvent, CloudIntegration, IncidentItem, MetricItem, NodeItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, ProbeStatusBadge, SectionHeader, SeverityBadge, SourceBadge, StatusBadge } from '../components/Badges'

export function OverviewPage() {
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [latest, setLatest] = useState<MetricItem[]>([])
  const [anomalies, setAnomalies] = useState<AnomalyEvent[]>([])
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [integrations, setIntegrations] = useState<CloudIntegration[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Universal filters
  const [providerFilter, setProviderFilter] = useState('all')
  const [platformFilter, setPlatformFilter] = useState('all')
  const [appFilter, setAppFilter] = useState('all')
  const [envFilter, setEnvFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')

  useEffect(() => {
    Promise.all([
      api.getNodes(),
      api.getLatestMetrics(),
      api.getAnomalyHistory(100),
      api.getIncidents(),
      api.getIntegrations(),
    ])
      .then(([n, m, a, inc, intg]) => {
        setNodes(n)
        setLatest(m)
        setAnomalies(a)
        setIncidents(inc)
        setIntegrations(intg)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load universal overview'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingCard />
  if (error) return <ErrorBanner message={error} />

  const filteredNodes = nodes.filter((n) => {
    if (providerFilter !== 'all' && n.cloud_provider !== providerFilter) return false
    if (platformFilter !== 'all' && n.platform !== platformFilter) return false
    if (appFilter !== 'all' && (n.application_name || 'unassigned') !== appFilter) return false
    if (envFilter !== 'all' && n.environment !== envFilter) return false
    if (statusFilter !== 'all' && n.probe_status !== statusFilter && n.status !== statusFilter) return false
    return true
  })

  const filteredNodeIds = new Set(filteredNodes.map((n) => n.id))
  const filteredMetrics = latest.filter((m) => filteredNodeIds.has(m.node_id))
  const healthyCount = filteredNodes.filter((n) => n.probe_status === 'HEALTHY' || n.status === 'online').length
  const unhealthyCount = filteredNodes.length - healthyCount
  const anomalyNodeIds = new Set(anomalies.filter((a) => a.is_anomaly && filteredNodeIds.has(a.node_id)).map((a) => a.node_id))
  const connectedProviders = integrations.filter((i) => i.status === 'CONNECTED').length

  const cpuMetrics = filteredMetrics.filter((m) => m.metric_availability?.cpu !== false && m.source !== 'probe')
  const memMetrics = filteredMetrics.filter((m) => m.metric_availability?.memory !== false && m.source !== 'probe')
  const latMetrics = filteredMetrics.filter((m) => m.app_latency_ms != null)
  const uptimeNodes = filteredNodes.filter((n) => n.uptime_percent != null)

  const avgCpu = cpuMetrics.length ? `${(cpuMetrics.reduce((s, m) => s + m.cpu_percent, 0) / cpuMetrics.length).toFixed(1)}%` : 'Unavailable'
  const avgMem = memMetrics.length ? `${(memMetrics.reduce((s, m) => s + m.memory_percent, 0) / memMetrics.length).toFixed(1)}%` : 'Unavailable'
  const avgLatency = latMetrics.length ? `${(latMetrics.reduce((s, m) => s + (m.app_latency_ms || 0), 0) / latMetrics.length).toFixed(1)} ms` : 'Unavailable'
  const avgErrorRate = filteredMetrics.length ? `${(filteredMetrics.reduce((s, m) => s + m.error_rate, 0) / filteredMetrics.length).toFixed(2)}%` : 'Unavailable'
  const avgUptime = uptimeNodes.length ? `${(uptimeNodes.reduce((s, n) => s + (n.uptime_percent || 0), 0) / uptimeNodes.length).toFixed(2)}%` : 'Unavailable'
  const openIncidents = incidents.filter((i) => i.status !== 'resolved' && filteredNodeIds.has(i.node_id)).length

  const unique = (arr: string[]) => Array.from(new Set(arr)).sort()

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Universal Multi-Cloud Overview"
        subtitle="Centralized observability across AWS, GCP, Azure, Render, Vercel, Netlify, Railway, Fly.io, DigitalOcean, Docker & Linux"
      />

      {/* Multi-Cloud Filters */}
      <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-[#111827] p-4 sm:grid-cols-5">
        <select value={providerFilter} onChange={(e) => setProviderFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Providers</option>
          {unique(nodes.map((n) => n.cloud_provider)).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={platformFilter} onChange={(e) => setPlatformFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Platforms</option>
          {unique(nodes.map((n) => n.platform)).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={appFilter} onChange={(e) => setAppFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Applications</option>
          {unique(nodes.map((n) => n.application_name || 'unassigned')).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={envFilter} onChange={(e) => setEnvFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Environments</option>
          {unique(nodes.map((n) => n.environment)).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white">
          <option value="all">All Statuses</option>
          {unique(nodes.map((n) => n.probe_status)).map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Services</span><Server className="h-4 w-4 text-sky-400" /></div>
          <p className="mt-2 text-2xl font-bold text-white">{filteredNodes.length}</p>
          <p className="text-[11px] text-emerald-400">{healthyCount} healthy · {unhealthyCount} unhealthy</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Cloud Links</span><Cloud className="h-4 w-4 text-teal-400" /></div>
          <p className="mt-2 text-2xl font-bold text-white">{connectedProviders}</p>
          <p className="text-[11px] text-slate-500">{integrations.length} total configured</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Avg Latency</span><Globe className="h-4 w-4 text-sky-400" /></div>
          <p className="mt-2 text-xl font-bold text-white">{avgLatency}</p>
          <p className="text-[11px] text-slate-500">Error rate: {avgErrorRate}</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>CPU / Memory</span><Cpu className="h-4 w-4 text-purple-400" /></div>
          <p className="mt-2 text-lg font-bold text-white">{avgCpu} / {avgMem}</p>
          <p className="text-[11px] text-slate-500">Agent-reported</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Uptime</span><CheckCircle2 className="h-4 w-4 text-emerald-400" /></div>
          <p className="mt-2 text-xl font-bold text-white">{avgUptime}</p>
          <p className="text-[11px] text-slate-500">External probe SLA</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <div className="flex justify-between text-xs text-slate-400"><span>Anomalies / Inc.</span><AlertOctagon className="h-4 w-4 text-rose-400" /></div>
          <p className="mt-2 text-2xl font-bold text-white">{anomalyNodeIds.size} / {openIncidents}</p>
          <p className="text-[11px] text-slate-500">Services w/ anomalies / open</p>
        </div>
      </div>

      {/* Monitored Services Table */}
      <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-white">
          <HardDrive className="h-4 w-4 text-sky-400" /> Monitored Services Across Clouds
        </h2>
        {filteredNodes.length === 0 ? (
          <EmptyState title="No services match filters" subtitle="Register a service in Infrastructure or adjust filters above." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2">Service</th>
                  <th className="px-3 py-2">Provider / Platform</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">CPU / Mem</th>
                  <th className="px-3 py-2">Latency / Uptime</th>
                  <th className="px-3 py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {filteredNodes.map((n) => {
                  const m = latest.find((item) => item.node_id === n.id)
                  const cpuStr = m && m.metric_availability?.cpu !== false && m.source !== 'probe' ? `${m.cpu_percent.toFixed(1)}%` : 'Unavailable'
                  const memStr = m && m.metric_availability?.memory !== false && m.source !== 'probe' ? `${m.memory_percent.toFixed(1)}%` : 'Unavailable'
                  return (
                    <tr key={n.id} className="hover:bg-slate-900/50">
                      <td className="px-3 py-3 font-medium text-white">
                        {n.name}
                        <div className="text-[11px] text-slate-500">{n.application_name || n.environment}</div>
                      </td>
                      <td className="px-3 py-3">
                        <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-sky-300">{n.cloud_provider}</span>{' '}
                        <span className="text-slate-400">{n.platform}</span>
                      </td>
                      <td className="px-3 py-3"><ProbeStatusBadge probeStatus={n.probe_status} /></td>
                      <td className="px-3 py-3 text-slate-300">{cpuStr} / {memStr}</td>
                      <td className="px-3 py-3 text-slate-300">
                        {m?.app_latency_ms != null ? `${m.app_latency_ms} ms` : 'Unavailable'} · {n.uptime_percent != null ? `${n.uptime_percent}%` : '—'}
                      </td>
                      <td className="px-3 py-3"><SourceBadge simulated={n.is_simulated} /></td>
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
                  <p className="text-xs text-slate-400">Rule: {inc.root_cause_rule || 'pending RCA'}</p>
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
