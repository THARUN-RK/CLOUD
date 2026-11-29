import { useEffect, useState } from 'react'
import { BrainCircuit } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { AnomalyEvent, AnomalyStatistics, NodeItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SeverityBadge, SourceBadge } from '../components/Badges'

export function AnomalyPage() {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [selectedNodeId, setSelectedNodeId] = useState('')
  const [history, setHistory] = useState<AnomalyEvent[]>([])
  const [stats, setStats] = useState<AnomalyStatistics | null>(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    Promise.all([api.getNodes(), api.getAnomalyHistory(50), api.getAnomalyStats()])
      .then(([n, h, s]) => {
        setNodes(n)
        if (!selectedNodeId && n.length > 0) setSelectedNodeId(n[0].id)
        setHistory(h)
        setStats(s)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load anomalies'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const handleAnalyze = async () => {
    if (!selectedNodeId) return
    setRunning(true)
    setError(null)
    try {
      await api.analyzeAnomaly(selectedNodeId, 10)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed')
    } finally {
      setRunning(false)
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="AI Anomaly Detection"
        subtitle="IsolationForest + Z-score baseline with calibrated severity thresholds"
        right={
          canOperate && (
            <div className="flex items-center gap-2">
              <select
                value={selectedNodeId}
                onChange={(e) => setSelectedNodeId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-sm text-white"
              >
                {nodes.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name}
                  </option>
                ))}
              </select>
              <button
                onClick={handleAnalyze}
                disabled={running || !selectedNodeId}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
              >
                <BrainCircuit className="h-4 w-4" />
                {running ? 'Analyzing...' : 'Run Analysis'}
              </button>
            </div>
          )
        }
      />

      {error && <ErrorBanner message={error} />}

      {stats && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <p className="text-xs text-slate-400">Total Analyzed</p>
            <p className="mt-1 text-xl font-bold text-white">{stats.total_events}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <p className="text-xs text-slate-400">Anomalies Flagged</p>
            <p className="mt-1 text-xl font-bold text-amber-300">{stats.total_anomalies}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <p className="text-xs text-slate-400">Mean Decision Score</p>
            <p className="mt-1 text-xl font-bold text-white">{stats.avg_score ?? '—'}</p>
          </div>
        </div>
      )}

      {history.length === 0 ? (
        <EmptyState title="No anomaly events yet" subtitle="Run anomaly analysis on a node with ingested metrics." />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3">Detector</th>
                <th className="px-4 py-3">Score</th>
                <th className="px-4 py-3">Anomaly</th>
                <th className="px-4 py-3">Severity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {history.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-900/40">
                  <td className="px-4 py-3 text-xs text-slate-300">{new Date(ev.detected_at).toLocaleString()}</td>
                  <td className="px-4 py-3"><SourceBadge simulated={ev.is_simulated} /></td>
                  <td className="px-4 py-3 text-xs text-slate-300">{ev.detector}</td>
                  <td className="px-4 py-3 font-mono text-xs text-white">{ev.anomaly_score.toFixed(4)}</td>
                  <td className="px-4 py-3 text-xs">{ev.is_anomaly ? <span className="text-rose-400">YES</span> : <span className="text-emerald-400">NO</span>}</td>
                  <td className="px-4 py-3"><SeverityBadge severity={ev.severity} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
