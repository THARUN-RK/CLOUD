import React, { useEffect, useState } from 'react'
import { Cloud, Plus, Server } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { HybridSummary, NodeItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge, StatusBadge } from '../components/Badges'

export function InfrastructurePage() {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [hybrid, setHybrid] = useState<HybridSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [hostname, setHostname] = useState('localhost')
  const [env, setEnv] = useState<'local' | 'aws'>('local')
  const [isSim, setIsSim] = useState(false)
  const [issuedKey, setIssuedKey] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    Promise.all([api.getNodes(), api.getHybridSummary()])
      .then(([n, h]) => {
        setNodes(n)
        setHybrid(h)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load infrastructure'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setIssuedKey(null)
    try {
      const res = await api.registerNode({ name, hostname, environment: env, is_simulated: isSim })
      setIssuedKey(res.api_key)
      setName('')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Infrastructure & Hybrid Inventory"
        subtitle="Local nodes vs AWS EC2 nodes (same agent, hashed per-node API keys)"
      />

      {error && <ErrorBanner message={error} />}

      {hybrid && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
          <Cloud className="mr-2 inline h-4 w-4 text-amber-300" />
          <strong>Hybrid Status:</strong> {hybrid.local_count} Local node(s), {hybrid.aws_count} AWS node(s).{' '}
          {hybrid.aws_verification_note}
        </div>
      )}

      {canOperate && (
        <form onSubmit={handleRegister} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <Plus className="h-4 w-4 text-sky-400" /> Register New Node
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <input
              type="text"
              required
              placeholder="Node name (e.g. local-node-2)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              required
              placeholder="Hostname"
              value={hostname}
              onChange={(e) => setHostname(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <select
              value={env}
              onChange={(e) => setEnv(e.target.value as 'local' | 'aws')}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="local">local</option>
              <option value="aws">aws (NOT VERIFIED)</option>
            </select>
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input type="checkbox" checked={isSim} onChange={(e) => setIsSim(e.target.checked)} />
                Simulated
              </label>
              <button type="submit" className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500">
                Register
              </button>
            </div>
          </div>
          {issuedKey && (
            <div className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
              Node API key (shown once, stored SHA-256 hashed): <code className="font-mono text-white">{issuedKey}</code>
            </div>
          )}
        </form>
      )}

      {nodes.length === 0 ? (
        <EmptyState title="No nodes registered" subtitle="Register a node above to begin collecting telemetry." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {nodes.map((n) => (
            <div key={n.id} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-2">
                  <Server className="h-5 w-5 text-sky-400" />
                  <div>
                    <h3 className="text-sm font-semibold text-white">{n.name}</h3>
                    <p className="text-xs text-slate-400">{n.hostname} · env={n.environment}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <SourceBadge simulated={n.is_simulated} />
                  <StatusBadge status={n.status} />
                </div>
              </div>
              {n.environment === 'aws' && (
                <p className="mt-2 text-xs font-medium text-amber-300">AWS EC2 Verification: NOT VERIFIED</p>
              )}
              <p className="mt-3 text-xs text-slate-500">
                Last seen: {n.last_seen_at ? new Date(n.last_seen_at).toLocaleString() : 'Never'}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
