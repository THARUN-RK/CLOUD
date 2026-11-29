import React, { useEffect, useState } from 'react'
import { Play, ShieldCheck, Wrench } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { NodeItem, RecoveryAction } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge, StatusBadge } from '../components/Badges'

export function SelfHealingPage() {
  const { canOperate } = useAuth()
  const [actions, setActions] = useState<RecoveryAction[]>([])
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [selectedNodeId, setSelectedNodeId] = useState('')
  const [targetContainer, setTargetContainer] = useState('cloudsentry-orders-service')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    Promise.all([api.getRecoveryActions(), api.getNodes()])
      .then(([a, n]) => {
        setActions(a)
        setNodes(n)
        if (!selectedNodeId && n.length > 0) setSelectedNodeId(n[0].id)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load recovery actions'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const handlePropose = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedNodeId) return
    setError(null)
    try {
      await api.proposeRecovery({ node_id: selectedNodeId, target_container: targetContainer })
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Proposal failed')
    }
  }

  const transition = async (fn: () => Promise<RecoveryAction>) => {
    setError(null)
    try {
      await fn()
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Transition failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Self-Healing Recovery"
        subtitle="Allowlisted container recovery via restricted docker-socket-proxy (proposed → pending_approval → approved → executing → verified | failed)"
      />

      {error && <ErrorBanner message={error} />}

      {canOperate && (
        <form onSubmit={handlePropose} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <Wrench className="h-4 w-4 text-sky-400" /> Propose Container Recovery
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <select
              value={selectedNodeId}
              onChange={(e) => setSelectedNodeId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name}
                </option>
              ))}
            </select>
            <input
              type="text"
              value={targetContainer}
              onChange={(e) => setTargetContainer(e.target.value)}
              placeholder="Allowlisted container name"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <button type="submit" className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500">
              Propose Recovery
            </button>
          </div>
        </form>
      )}

      {actions.length === 0 ? (
        <EmptyState title="No recovery actions" subtitle="Propose a recovery action for an allowlisted container above." />
      ) : (
        <div className="space-y-3">
          {actions.map((act) => (
            <div key={act.id} className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#111827] p-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-semibold text-white">{act.target_container}</span>
                  <StatusBadge status={act.status} />
                  <SourceBadge simulated={act.is_simulated} />
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  Retries: {act.retry_count} · Duration: {act.duration_ms != null ? `${act.duration_ms}ms` : '—'}
                  {act.result_message ? ` · ${act.result_message}` : ''}
                </p>
              </div>
              {canOperate && (
                <div className="flex items-center gap-2">
                  {act.status === 'proposed' && (
                    <button
                      onClick={() => transition(() => api.submitRecovery(act.id))}
                      className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                    >
                      Submit
                    </button>
                  )}
                  {(act.status === 'proposed' || act.status === 'pending_approval') && (
                    <button
                      onClick={() => transition(() => api.approveRecovery(act.id))}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" /> Approve
                    </button>
                  )}
                  {(act.status === 'approved' || act.status === 'failed') && (
                    <button
                      onClick={() => transition(() => api.executeRecovery(act.id))}
                      className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
                    >
                      <Play className="h-3.5 w-3.5" /> Execute
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
