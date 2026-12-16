import { useEffect, useState } from 'react'
import { Coins, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { HybridSummary, NodeItem, OptimizationRecommendation } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge, StatusBadge } from '../components/Badges'

export function OptimizationPage() {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [selectedNodeId, setSelectedNodeId] = useState('')
  const [recs, setRecs] = useState<OptimizationRecommendation[]>([])
  const [hybrid, setHybrid] = useState<HybridSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    Promise.all([api.getNodes(), api.getRecommendations(), api.getHybridSummary()])
      .then(([n, r, h]) => {
        setNodes(n)
        if (!selectedNodeId && n.length > 0) setSelectedNodeId(n[0].id)
        setRecs(r)
        setHybrid(h)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load optimization data'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const runAnalysis = async () => {
    if (!selectedNodeId) return
    setError(null)
    try {
      await api.analyzeOptimization(selectedNodeId)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Optimization scan failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Cost Optimization & Hybrid View"
        subtitle="Idle-resource recommendations only (never auto-resizes) using configurable assumed pricing"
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
                onClick={runAnalysis}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-sky-500"
              >
                <Sparkles className="h-4 w-4" /> Scan Idle Resources
              </button>
            </div>
          )
        }
      />

      {error && <ErrorBanner message={error} />}

      {hybrid && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <h3 className="text-sm font-semibold text-white">Local Nodes ({hybrid.local_count})</h3>
            <div className="mt-2 space-y-2 text-xs text-slate-300">
              {hybrid.local_nodes.map((ln) => (
                <div key={ln.node_id} className="flex items-center justify-between rounded bg-slate-900/70 p-2">
                  <span>{ln.node_name} (avg CPU {ln.avg_cpu_percent ?? '—'}%)</span>
                  <SourceBadge simulated={ln.is_simulated} />
                </div>
              ))}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <h3 className="text-sm font-semibold text-white">External Free-Cloud Nodes ({hybrid.external_count ?? 0})</h3>
            <p className="mt-1 text-xs text-teal-300">{hybrid.external_note || 'Koyeb / Hugging Face Spaces free-tier nodes'}</p>
            <div className="mt-2 space-y-2 text-xs text-slate-300">
              {(hybrid.external_nodes || []).map((en) => (
                <div key={en.node_id} className="flex items-center justify-between rounded bg-slate-900/70 p-2">
                  <span>{en.node_name} (avg CPU {en.avg_cpu_percent ?? '—'}%)</span>
                  <SourceBadge simulated={en.is_simulated} />
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {recs.length === 0 ? (
        <EmptyState title="No optimization recommendations" subtitle="Run an idle-resource scan on a node to check savings opportunities." />
      ) : (
        <div className="space-y-3">
          {recs.map((r) => (
            <div key={r.id} className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#111827] p-4">
              <div>
                <div className="flex items-center gap-2">
                  <Coins className="h-4 w-4 text-emerald-400" />
                  <h3 className="text-sm font-semibold text-white">{r.title}</h3>
                  <StatusBadge status={r.status} />
                  <SourceBadge simulated={r.is_simulated} />
                </div>
                <p className="mt-1 text-xs text-slate-400">{r.description}</p>
                <p className="mt-1 text-xs text-emerald-300">
                  Est. Monthly Savings: ${r.estimated_monthly_savings_usd.toFixed(2)} · {r.assumed_pricing_note}
                </p>
              </div>
              {canOperate && r.status === 'open' && (
                <button
                  onClick={() => api.updateRecommendationStatus(r.id, 'dismissed').then(load)}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-700"
                >
                  Dismiss
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
