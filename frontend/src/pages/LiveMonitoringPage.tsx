import { useCallback, useEffect, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, AlertTriangle, BrainCircuit, Cpu, Globe, Radio } from 'lucide-react'
import { api, getAccessToken, getWsBaseUrl } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { AnomalyEvent, IncidentItem, MetricItem, NodeItem } from '../types/api'
import {
  EmptyState,
  ErrorBanner,
  LoadingCard,
  ProbeStatusBadge,
  SectionHeader,
  SeverityBadge,
  SourceBadge,
  StatusBadge,
} from '../components/Badges'

export function LiveMonitoringPage({ initialNodeId }: { initialNodeId?: string } = {}) {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [selectedNodeId, setSelectedNodeId] = useState<string>(initialNodeId || '')
  const [agentMetrics, setAgentMetrics] = useState<MetricItem[]>([])
  const [probeHistory, setProbeHistory] = useState<MetricItem[]>([])
  const [anomalies, setAnomalies] = useState<AnomalyEvent[]>([])
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [wsConnected, setWsConnected] = useState(false)
  const [probing, setProbing] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (initialNodeId) {
      setSelectedNodeId(initialNodeId)
    }
  }, [initialNodeId])

  const loadNodeDetails = useCallback((nodeId: string) => {
    if (!nodeId) return
    Promise.all([
      api.getMetricHistory(nodeId, 80),
      api.getNodeHealthChecks(nodeId, 30).catch(() => null),
      api.getAnomalyHistory(100).catch(() => []),
      api.getIncidents(),
      api.getNodes(),
    ])
      .then(([allMetrics, probeRows, allAnomalies, allIncidents, allNodes]) => {
        setAgentMetrics(allMetrics.filter((m) => m.source !== 'probe'))
        setProbeHistory(probeRows ?? allMetrics.filter((m) => m.source === 'probe'))
        setAnomalies(allAnomalies.filter((a) => a.node_id === nodeId))
        setIncidents(allIncidents.filter((i) => i.node_id === nodeId))
        setNodes(allNodes)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load application telemetry'))
  }, [])

  useEffect(() => {
    api
      .getNodes()
      .then((n) => {
        setNodes(n)
        if (!initialNodeId && n.length > 0) setSelectedNodeId(n[0].id)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load nodes'))
      .finally(() => setLoading(false))
  }, [initialNodeId])

  useEffect(() => {
    if (selectedNodeId) {
      loadNodeDetails(selectedNodeId)
    }
  }, [selectedNodeId, loadNodeDetails])

  useEffect(() => {
    const token = getAccessToken()
    if (!token) return
    const wsBase = getWsBaseUrl()
    const ws = new WebSocket(`${wsBase}/api/v1/ws/metrics?token=${encodeURIComponent(token)}`)
    ws.onopen = () => setWsConnected(true)
    ws.onclose = () => setWsConnected(false)
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data)
        if (msg.event === 'metric_ingested' && msg.data?.node_id === selectedNodeId) {
          const item = msg.data as MetricItem
          if (item.source === 'probe') {
            setProbeHistory((prev) => [...prev.slice(-29), item])
          } else {
            setAgentMetrics((prev) => [...prev.slice(-39), item])
          }
        } else if (
          (msg.event === 'probe_updated' && msg.data?.node_id === selectedNodeId) ||
          (['anomaly_detected', 'telemetry_stale'].includes(msg.event) && msg.node_id === selectedNodeId)
        ) {
          loadNodeDetails(selectedNodeId)
        }
      } catch {
        // ignore malformed frames
      }
    }
    return () => ws.close()
  }, [selectedNodeId, loadNodeDetails])

  const handleProbeNow = async () => {
    if (!selectedNodeId) return
    setError(null)
    setProbing(true)
    try {
      await api.probeNode(selectedNodeId)
      loadNodeDetails(selectedNodeId)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Probe failed')
    } finally {
      setProbing(false)
    }
  }

  if (loading) return <LoadingCard />
  if (error) return <ErrorBanner message={error} />

  const selectedNode = nodes.find((n) => n.id === selectedNodeId)
  const latestProbe = probeHistory.length > 0 ? probeHistory[probeHistory.length - 1] : null
  const latestProbeDetail =
    (latestProbe?.container_health?.probe as { detail?: string } | undefined)?.detail || null

  const agentChartData = agentMetrics.map((m) => ({
    time: new Date(m.recorded_at).toLocaleTimeString(),
    cpu: m.cpu_percent,
    memory: m.memory_percent,
    disk: m.disk_percent,
    errorRate: m.error_rate,
    latency: m.app_latency_ms ?? 0,
  }))

  const probeChartData = probeHistory.map((m) => ({
    time: new Date(m.recorded_at).toLocaleTimeString(),
    latency: m.app_latency_ms ?? 0,
    availability: m.availability ?? 0,
    errorRate: m.error_rate,
  }))

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Live Application Monitoring"
        subtitle="External Health Checks (APScheduler) + Internal Container Telemetry (X-Node-Key Agent)"
        right={
          <div className="flex flex-wrap items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
                wsConnected
                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                  : 'border-slate-700 bg-slate-800 text-slate-400'
              }`}
            >
              <Radio className="h-3.5 w-3.5" /> {wsConnected ? 'WS Live' : 'WS Disconnected'}
            </span>
            {selectedNode && <SourceBadge simulated={selectedNode.is_simulated} />}
            {canOperate && selectedNode && (
              <button
                onClick={handleProbeNow}
                disabled={probing}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-60"
              >
                <Activity className="h-3.5 w-3.5" /> {probing ? 'Probing...' : 'Probe Now'}
              </button>
            )}
            <select
              value={selectedNodeId}
              onChange={(e) => setSelectedNodeId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-sm text-white"
            >
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name} ({n.cloud_provider} · {n.is_simulated ? 'SIMULATED' : 'REAL'})
                </option>
              ))}
            </select>
          </div>
        }
      />

      {selectedNode && (
        <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-800 bg-[#111827] p-4 sm:grid-cols-4">
          <div>
            <p className="text-xs text-slate-400">Application & Platform</p>
            <p className="mt-1 text-sm font-semibold text-white">{selectedNode.name}</p>
            <p className="text-xs text-slate-500">{selectedNode.cloud_provider.toUpperCase()} · {selectedNode.platform}</p>
          </div>
          <div>
            <p className="text-xs text-slate-400">External Status</p>
            <div className="mt-1"><ProbeStatusBadge probeStatus={selectedNode.app_state || selectedNode.probe_status} /></div>
            <p className="mt-1 text-[11px] text-slate-500">
              Uptime: {selectedNode.uptime_percent != null ? `${selectedNode.uptime_percent}%` : '—'}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-400">Internal Agent Status</p>
            <p className={`mt-1 text-sm font-semibold ${
              selectedNode.telemetry_status === 'ACTIVE'
                ? 'text-emerald-400'
                : selectedNode.telemetry_status === 'STALE'
                  ? 'text-amber-400'
                  : 'text-slate-400'
            }`}>
              {selectedNode.telemetry_status === 'NOT_INSTALLED' ? 'Agent Not Installed' : selectedNode.telemetry_status}
            </p>
            <p className="text-[11px] text-slate-500">
              Last telemetry: {selectedNode.last_telemetry_at ? new Date(selectedNode.last_telemetry_at).toLocaleString() : 'Never'}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-400">Last External Check</p>
            <p className="mt-1 text-xs text-slate-200">
              Checked: {selectedNode.last_probe_at ? new Date(selectedNode.last_probe_at).toLocaleTimeString() : 'Never'}
            </p>
            <p className="text-[11px] text-slate-400">
              HTTP: {latestProbe?.http_status ?? '—'} · Latency: {latestProbe?.app_latency_ms != null ? `${latestProbe.app_latency_ms} ms` : '—'}
            </p>
            <p className="text-[11px] text-slate-400">
              OK: {selectedNode.last_success_probe_at ? new Date(selectedNode.last_success_probe_at).toLocaleTimeString() : 'Never'} ·{' '}
              Fail: {selectedNode.last_failure_probe_at ? new Date(selectedNode.last_failure_probe_at).toLocaleTimeString() : 'None'}
            </p>
            {latestProbeDetail && latestProbeDetail !== 'ok' && (
              <p className="mt-0.5 text-[11px] text-rose-400">Detail: {latestProbeDetail}</p>
            )}
          </div>
        </div>
      )}

      {/* Internal Telemetry Section */}
      <div className="space-y-4">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
          <Cpu className="h-4 w-4 text-purple-400" /> Internal Telemetry Data (Process / Container Agent)
        </h2>
        {selectedNode?.telemetry_status === 'STALE' && (
          <div className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Internal telemetry agent stopped reporting (stale). Check the service or agent logs.
          </div>
        )}
        {agentChartData.length === 0 ? (
          <EmptyState
            title="Agent Not Installed"
            subtitle="No internal CPU/memory telemetry received for this application. External health checks still run below."
          />
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="mb-4 text-sm font-semibold text-white">CPU, Memory & Disk Utilization (%)</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={agentChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="time" stroke="#9ca3af" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#9ca3af" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }} />
                    <Legend />
                    <Line type="monotone" dataKey="cpu" stroke="#38bdf8" dot={false} strokeWidth={2} name="CPU %" />
                    <Line type="monotone" dataKey="memory" stroke="#a855f7" dot={false} strokeWidth={2} name="Memory %" />
                    <Line type="monotone" dataKey="disk" stroke="#10b981" dot={false} strokeWidth={2} name="Disk %" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="mb-4 text-sm font-semibold text-white">Application Error Rate (%)</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={agentChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="time" stroke="#9ca3af" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#9ca3af" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }} />
                    <Legend />
                    <Line type="monotone" dataKey="errorRate" stroke="#f43f5e" dot={false} strokeWidth={2} name="Error Rate %" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* External Health Check Section */}
      <div className="space-y-4">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
          <Globe className="h-4 w-4 text-sky-400" /> External Monitoring Data (Agentless HTTP Health Checks)
        </h2>
        {probeChartData.length === 0 ? (
          <EmptyState title="No external health checks recorded" subtitle="Configure a Health URL on this service or trigger Probe Now in Infrastructure." />
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="mb-4 text-sm font-semibold text-white">External Response Time (ms)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={probeChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="time" stroke="#9ca3af" fontSize={11} />
                    <YAxis stroke="#9ca3af" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }} />
                    <Legend />
                    <Line type="monotone" dataKey="latency" stroke="#f59e0b" dot={false} strokeWidth={2} name="Probe Latency (ms)" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="mb-4 text-sm font-semibold text-white">External Availability / Uptime (%)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={probeChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="time" stroke="#9ca3af" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#9ca3af" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }} />
                    <Legend />
                    <Line type="monotone" dataKey="availability" stroke="#10b981" dot={false} strokeWidth={2} name="Availability %" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#111827] p-5 lg:col-span-2">
              <h3 className="mb-3 text-sm font-semibold text-white">Recent Health-Check History</h3>
              <div className="max-h-64 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-1.5">Time</th>
                      <th className="py-1.5">HTTP</th>
                      <th className="py-1.5">Latency</th>
                      <th className="py-1.5">Avail</th>
                      <th className="py-1.5">Status / Error</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {[...probeHistory].reverse().slice(0, 12).map((p) => {
                      const probeInfo = (p.container_health?.probe as { status?: string; detail?: string } | undefined) || {}
                      return (
                        <tr key={p.id}>
                          <td className="py-1.5 text-slate-400">{new Date(p.recorded_at).toLocaleTimeString()}</td>
                          <td className="py-1.5 text-slate-200">{p.http_status ?? 'ERR'}</td>
                          <td className="py-1.5 text-slate-200">{p.app_latency_ms != null ? `${p.app_latency_ms} ms` : '—'}</td>
                          <td className="py-1.5">
                            <span className={(p.availability ?? 0) >= 100 ? 'text-emerald-400' : 'text-rose-400'}>
                              {(p.availability ?? 0) >= 100 ? 'UP' : 'DOWN'}
                            </span>
                          </td>
                          <td className="py-1.5 text-slate-300">
                            {probeInfo.status || '—'} {probeInfo.detail ? `(${probeInfo.detail})` : ''}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Service Anomaly History */}
      <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <BrainCircuit className="h-4 w-4 text-amber-400" /> Service Anomaly History
        </h2>
        {anomalies.length === 0 ? (
          <EmptyState title="No anomalies recorded for this service" subtitle="IsolationForest and Z-score events for this service appear here." />
        ) : (
          <div className="space-y-2">
            {anomalies.slice(0, 6).map((a) => (
              <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 p-3 text-xs">
                <div>
                  <p className="font-medium text-white">
                    {a.detector} · score={a.anomaly_score} · {a.is_anomaly ? 'ANOMALY' : 'NORMAL'}
                  </p>
                  <p className="text-slate-400">{new Date(a.detected_at).toLocaleString()}</p>
                </div>
                <SeverityBadge severity={a.severity} />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Application Incident History */}
      <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <Activity className="h-4 w-4 text-rose-400" /> Application Incident History
        </h2>
        {incidents.length === 0 ? (
          <EmptyState title="No incidents for this application" subtitle="Incidents are created automatically when anomalies or sustained outages occur." />
        ) : (
          <div className="space-y-2">
            {incidents.slice(0, 8).map((inc) => (
              <div key={inc.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <div>
                  <p className="text-sm font-medium text-white">{inc.title}</p>
                  <p className="text-xs text-slate-400">
                    RCA: {inc.root_cause_rule || 'pending'} · {inc.description}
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
