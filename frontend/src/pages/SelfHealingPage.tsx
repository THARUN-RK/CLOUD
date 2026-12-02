import React, { useEffect, useState } from 'react'
import { Play, Plus, ShieldCheck, Wrench } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { AllowlistItem, NodeItem, RecoveryAction } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge, StatusBadge } from '../components/Badges'

export function SelfHealingPage() {
  const { canOperate } = useAuth()
  const [actions, setActions] = useState<RecoveryAction[]>([])
  const [allowlist, setAllowlist] = useState<AllowlistItem[]>([])
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [selectedNodeId, setSelectedNodeId] = useState('')
  const [targetServiceId, setTargetServiceId] = useState('')

  const [newSvcId, setNewSvcId] = useState('')
  const [newSvcName, setNewSvcName] = useState('')
  const [newHealthUrl, setNewHealthUrl] = useState('')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    Promise.all([api.getRecoveryActions(), api.getAllowlist(), api.getNodes()])
      .then(([a, al, n]) => {
        setActions(a)
        setAllowlist(al)
        setNodes(n)
        if (!selectedNodeId && n.length > 0) setSelectedNodeId(n[0].id)
        if (!targetServiceId && al.length > 0) setTargetServiceId(al[0].service_id)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load recovery actions'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const handleAddAllowlist = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await api.addToAllowlist({ service_id: newSvcId, service_name: newSvcName, health_url: newHealthUrl || null })
      setNewSvcId('')
      setNewSvcName('')
      setNewHealthUrl('')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add allowlist entry')
    }
  }

  const handlePropose = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedNodeId || !targetServiceId) return
    setError(null)
    try {
      await api.proposeRecovery({ node_id: selectedNodeId, target_container: targetServiceId })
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
        title="Self-Healing Recovery (Render API)"
        subtitle="Allowlisted Render service restarts via Render REST API (proposed → pending_approval → approved → executing → verified | failed)"
      />

      {error && <ErrorBanner message={error} />}

      {canOperate && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <form onSubmit={handleAddAllowlist} className="rounded-xl border border-slate-800 bg-[#111827] p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Plus className="h-4 w-4 text-emerald-400" /> DB Allowlist (Render Service IDs)
            </h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <input
                type="text"
                required
                placeholder="srv-..."
                value={newSvcId}
                onChange={(e) => setNewSvcId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
              />
              <input
                type="text"
                required
                placeholder="Service name"
                value={newSvcName}
                onChange={(e) => setNewSvcName(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
              />
              <input
                type="url"
                placeholder="https://.../health"
                value={newHealthUrl}
                onChange={(e) => setNewHealthUrl(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
              />
            </div>
            <button type="submit" className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500">
              Add to Allowlist
            </button>
          </form>

          <form onSubmit={handlePropose} className="rounded-xl border border-slate-800 bg-[#111827] p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Wrench className="h-4 w-4 text-sky-400" /> Propose Render Service Restart
            </h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={selectedNodeId}
                onChange={(e) => setSelectedNodeId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
              >
                {nodes.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={targetServiceId}
                onChange={(e) => setTargetServiceId(e.target.value)}
                placeholder="Allowlisted Render service ID (srv-...)"
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
              />
            </div>
            <button type="submit" className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500">
              Propose Recovery
            </button>
          </form>
        </div>
      )}

      {allowlist.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
          <h3 className="mb-2 text-xs font-semibold uppercase text-slate-400">Active Allowlisted Services</h3>
          <div className="flex flex-wrap gap-2">
            {allowlist.filter((a) => a.is_active).map((a) => (
              <span key={a.id} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 text-xs text-slate-200">
                <strong className="text-sky-300">{a.service_name}</strong> ({a.service_id})
              </span>
            ))}
          </div>
        </div>
      )}

      {actions.length === 0 ? (
        <EmptyState title="No recovery actions" subtitle="Propose a recovery action for an allowlisted Render service above." />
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
