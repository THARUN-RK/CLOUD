import { useEffect, useState } from 'react'
import { Activity, AlertOctagon, Cpu, Server, Wrench } from 'lucide-react'
import { api } from '../lib/api'
import type { AnomalyStatistics, IncidentItem, MetricItem, NodeItem, RecoveryAction } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SeverityBadge, SourceBadge, StatusBadge } from '../components/Badges'

export function OverviewPage() {
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [latest, setLatest] = useState<MetricItem[]>([])
  const [stats, setStats] = useState<AnomalyStatistics | null>(null)
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [recoveries, setRecoveries] = useState<RecoveryAction[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([
      api.getNodes(),
      api.getLatestMetrics(),
      api.getAnomalyStats(),
      api.getIncidents(),
      api.getRecoveryActions(),
    ])
      .then(([n, m, s, inc, rec]) => {
        setNodes(n)
        setLatest(m)
        setStats(s)
        setIncidents(inc)
        setRecoveries(rec)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load overview'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingCard />
  if (error) return <ErrorBanner message={error} />

  const openIncidents = incidents.filter((i) => i.status !== 'resolved').length
  const avgCpu = latest.length ? (latest.reduce((a, b) => a + b.cpu_percent, 0) / latest.length).toFixed(1) : '—'

  return (
    <div className="space-y-6">
      <SectionHeader title="System Overview" subtitle="Live fleet posture, anomaly summary, and active incidents from backend API" />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase">Monitored Nodes</span>
            <Server className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{nodes.length}</p>
          <p className="mt-1 text-xs text-slate-500">
            {nodes.filter((n) => !n.is_simulated).length} real · {nodes.filter((n) => n.is_simulated).length} simulated
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase">Fleet Avg CPU</span>
            <Cpu className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{avgCpu}%</p>
          <p className="mt-1 text-xs text-slate-500">Across {latest.length} reporting nodes</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase">Anomalies Detected</span>
            <Activity className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{stats?.total_anomalies ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">
            Rate: {stats ? `${(stats.anomaly_rate * 100).toFixed(1)}%` : '0%'} ({stats?.total_events ?? 0} analyzed)
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase">Open Incidents</span>
            <AlertOctagon className="h-4 w-4 text-rose-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{openIncidents}</p>
          <p className="mt-1 text-xs text-slate-500">{recoveries.length} recovery actions logged</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="mb-4 text-sm font-semibold text-white">Recent Incidents</h2>
          {incidents.length === 0 ? (
            <EmptyState title="No incidents recorded" subtitle="Incidents appear automatically when anomalies are detected." />
          ) : (
            <div className="space-y-3">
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

        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-white">
            <Wrench className="h-4 w-4 text-sky-400" /> Latest Node Telemetry
          </h2>
          {latest.length === 0 ? (
            <EmptyState title="No telemetry ingested yet" subtitle="Register a node in Infrastructure or deploy sample services to stream metrics." />
          ) : (
            <div className="space-y-3">
              {latest.map((m) => {
                const node = nodes.find((n) => n.id === m.node_id)
                return (
                  <div key={m.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-white">{node?.name || m.node_id.slice(0, 8)}</span>
                        <SourceBadge simulated={m.is_simulated} />
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        CPU {m.cpu_percent.toFixed(1)}% · Mem {m.memory_percent.toFixed(1)}% · Disk {m.disk_percent.toFixed(1)}% · Latency{' '}
                        {m.app_latency_ms != null ? `${m.app_latency_ms}ms` : 'n/a'}
                      </p>
                    </div>
                    <StatusBadge status={node?.status || 'online'} />
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
