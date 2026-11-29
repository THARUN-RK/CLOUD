import { useEffect, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Radio } from 'lucide-react'
import { api, getAccessToken } from '../lib/api'
import type { MetricItem, NodeItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge } from '../components/Badges'

export function LiveMonitoringPage() {
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [selectedNodeId, setSelectedNodeId] = useState<string>('')
  const [metrics, setMetrics] = useState<MetricItem[]>([])
  const [wsConnected, setWsConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .getNodes()
      .then((n) => {
        setNodes(n)
        if (n.length > 0) setSelectedNodeId(n[0].id)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load nodes'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (!selectedNodeId) return
    api
      .getMetricHistory(selectedNodeId, 40)
      .then(setMetrics)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load metric history'))
  }, [selectedNodeId])

  useEffect(() => {
    const token = getAccessToken()
    if (!token) return
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${proto}//${window.location.host}/api/v1/ws/metrics?token=${encodeURIComponent(token)}`)
    ws.onopen = () => setWsConnected(true)
    ws.onclose = () => setWsConnected(false)
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data)
        if (msg.event === 'metric_ingested' && msg.data?.node_id === selectedNodeId) {
          setMetrics((prev) => [...prev.slice(-39), msg.data as MetricItem])
        }
      } catch {
        // ignore malformed frames
      }
    }
    return () => ws.close()
  }, [selectedNodeId])

  if (loading) return <LoadingCard />
  if (error) return <ErrorBanner message={error} />

  const selectedNode = nodes.find((n) => n.id === selectedNodeId)
  const chartData = metrics.map((m) => ({
    time: new Date(m.recorded_at).toLocaleTimeString(),
    cpu: m.cpu_percent,
    memory: m.memory_percent,
    disk: m.disk_percent,
    latency: m.app_latency_ms ?? 0,
  }))

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Live Monitoring"
        subtitle="Real-time WebSocket stream + time-series telemetry charts"
        right={
          <div className="flex items-center gap-3">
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
            <select
              value={selectedNodeId}
              onChange={(e) => setSelectedNodeId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-sm text-white"
            >
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name} ({n.is_simulated ? 'SIMULATED' : 'REAL'})
                </option>
              ))}
            </select>
          </div>
        }
      />

      {chartData.length === 0 ? (
        <EmptyState title="No metrics for selected node" subtitle="Run agent/agent.py to stream live telemetry." />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h2 className="mb-4 text-sm font-semibold text-white">CPU, Memory & Disk Utilization (%)</h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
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
            <h2 className="mb-4 text-sm font-semibold text-white">Application Probe Latency (ms)</h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                  <XAxis dataKey="time" stroke="#9ca3af" fontSize={11} />
                  <YAxis stroke="#9ca3af" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }} />
                  <Legend />
                  <Line type="monotone" dataKey="latency" stroke="#f59e0b" dot={false} strokeWidth={2} name="Latency (ms)" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
