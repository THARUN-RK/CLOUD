import React, { useEffect, useState } from 'react'
import { Activity, Cloud, Plus, Server } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { HybridSummary, NodeItem } from '../types/api'
import {
  EmptyState,
  ErrorBanner,
  LoadingCard,
  NodeTypeBadge,
  ProbeStatusBadge,
  SectionHeader,
  SourceBadge,
  StatusBadge,
} from '../components/Badges'

export function InfrastructurePage() {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [hybrid, setHybrid] = useState<HybridSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [hostname, setHostname] = useState('orders.onrender.com')
  const [env, setEnv] = useState<'render' | 'external' | 'local'>('render')
  const [nodeType, setNodeType] = useState<'RENDER_SERVICE' | 'RENDER_API' | 'EXTERNAL_CLOUD'>('RENDER_SERVICE')
  const [healthUrl, setHealthUrl] = useState('')
  const [renderServiceId, setRenderServiceId] = useState('')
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
      const res = await api.registerNode({
        name,
        hostname,
        environment: env,
        node_type: nodeType,
        health_url: healthUrl || null,
        render_service_id: renderServiceId || null,
        is_simulated: isSim,
      })
      setIssuedKey(res.api_key)
      setName('')
      setHealthUrl('')
      setRenderServiceId('')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed')
    }
  }

  const handleProbe = async (nodeId: string) => {
    setError(null)
    try {
      await api.probeNode(nodeId)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Probe failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Infrastructure & Hybrid Inventory"
        subtitle="Render Web Services (RENDER_API / RENDER_SERVICE) & External Free-Cloud nodes (Koyeb / HF Spaces)"
      />

      {error && <ErrorBanner message={error} />}

      {hybrid && (
        <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 p-4 text-xs text-teal-200">
          <Cloud className="mr-2 inline h-4 w-4 text-teal-300" />
          <strong>Hybrid Status:</strong> {hybrid.local_count} Render/Local node(s), {hybrid.external_count ?? 0} External Free-Cloud node(s).{' '}
          {hybrid.external_note || 'External free-tier nodes (Koyeb / Hugging Face Spaces) use the same embedded telemetry & /health probe.'}
        </div>
      )}

      {canOperate && (
        <form onSubmit={handleRegister} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <Plus className="h-4 w-4 text-sky-400" /> Register New Node
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              placeholder="Node name (e.g. orders-service)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              required
              placeholder="Hostname (e.g. orders.onrender.com)"
              value={hostname}
              onChange={(e) => setHostname(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <select
              value={nodeType}
              onChange={(e) => {
                const nt = e.target.value as 'RENDER_SERVICE' | 'RENDER_API' | 'EXTERNAL_CLOUD'
                setNodeType(nt)
                setEnv(nt === 'EXTERNAL_CLOUD' ? 'external' : 'render')
              }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="RENDER_SERVICE">RENDER_SERVICE</option>
              <option value="RENDER_API">RENDER_API</option>
              <option value="EXTERNAL_CLOUD">EXTERNAL_CLOUD (Koyeb / HF Spaces)</option>
            </select>
            <input
              type="url"
              placeholder="Health URL (https://.../health)"
              value={healthUrl}
              onChange={(e) => setHealthUrl(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              placeholder="Render Service ID (srv-...)"
              value={renderServiceId}
              onChange={(e) => setRenderServiceId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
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
        <EmptyState title="No nodes registered" subtitle="Register a Render service above to begin collecting telemetry." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {nodes.map((n) => (
            <div key={n.id} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Server className="h-5 w-5 text-sky-400" />
                  <div>
                    <h3 className="text-sm font-semibold text-white">{n.name}</h3>
                    <p className="text-xs text-slate-400">{n.hostname}</p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <NodeTypeBadge nodeType={n.node_type} />
                  <ProbeStatusBadge probeStatus={n.probe_status} />
                  <SourceBadge simulated={n.is_simulated} />
                  <StatusBadge status={n.status} />
                </div>
              </div>
              {n.health_url && <p className="mt-2 text-xs text-slate-400">Health URL: {n.health_url}</p>}
              {n.environment === 'aws' && (
                <p className="mt-2 text-xs font-medium text-amber-300">AWS EC2 Verification: NOT VERIFIED</p>
              )}
              <div className="mt-3 flex items-center justify-between">
                <p className="text-xs text-slate-500">
                  Last seen: {n.last_seen_at ? new Date(n.last_seen_at).toLocaleString() : 'Never'}
                </p>
                {canOperate && n.health_url && (
                  <button
                    onClick={() => handleProbe(n.id)}
                    className="inline-flex items-center gap-1 rounded bg-slate-800 px-2.5 py-1 text-xs text-sky-300 hover:bg-slate-700"
                  >
                    <Activity className="h-3 w-3" /> Probe Now
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
