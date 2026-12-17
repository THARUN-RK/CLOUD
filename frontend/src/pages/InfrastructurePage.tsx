import React, { useEffect, useState } from 'react'
import { Activity, Cloud, Edit3, Plus, Server } from 'lucide-react'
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
  const [cloudProvider, setCloudProvider] = useState('render')
  const [platform, setPlatform] = useState('web_service')
  const [monitoringMethod, setMonitoringMethod] = useState<'both' | 'agentless' | 'agent'>('both')
  const [env, setEnv] = useState('render')
  const [nodeType, setNodeType] = useState('RENDER_SERVICE')
  const [serviceUrl, setServiceUrl] = useState('')
  const [healthUrl, setHealthUrl] = useState('')
  const [renderServiceId, setRenderServiceId] = useState('')
  const [isSim, setIsSim] = useState(false)
  const [issuedKey, setIssuedKey] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editHealthUrl, setEditHealthUrl] = useState('')
  const [editServiceUrl, setEditServiceUrl] = useState('')
  const [editRenderId, setEditRenderId] = useState('')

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
        cloud_provider: cloudProvider,
        platform,
        monitoring_method: monitoringMethod,
        node_type: nodeType,
        service_url: serviceUrl || null,
        health_url: healthUrl || null,
        render_service_id: renderServiceId || null,
        is_simulated: isSim,
      })
      setIssuedKey(res.api_key)
      setName('')
      setServiceUrl('')
      setHealthUrl('')
      setRenderServiceId('')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed')
    }
  }

  const handleSaveEdit = async (nodeId: string) => {
    setError(null)
    try {
      await api.updateNode(nodeId, {
        service_url: editServiceUrl || null,
        health_url: editHealthUrl || null,
        render_service_id: editRenderId || null,
      })
      setEditingId(null)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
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
              value={cloudProvider}
              onChange={(e) => {
                const cp = e.target.value
                setCloudProvider(cp)
                setEnv(cp === 'render' ? 'render' : 'external')
                setNodeType(cp === 'render' ? 'RENDER_SERVICE' : 'EXTERNAL_CLOUD')
              }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="render">Render</option>
              <option value="aws">AWS</option>
              <option value="gcp">GCP</option>
              <option value="azure">Azure</option>
              <option value="vercel">Vercel</option>
              <option value="netlify">Netlify</option>
              <option value="railway">Railway</option>
              <option value="flyio">Fly.io</option>
              <option value="digitalocean">DigitalOcean</option>
              <option value="docker">Docker</option>
              <option value="kubernetes">Kubernetes</option>
              <option value="linux">Linux / On-Premise</option>
            </select>
            <select
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="web_service">web_service</option>
              <option value="ec2">ec2</option>
              <option value="gce">gce</option>
              <option value="azure_vm">azure_vm</option>
              <option value="serverless">serverless</option>
              <option value="container">container</option>
              <option value="k8s_pod">k8s_pod</option>
              <option value="linux_server">linux_server</option>
            </select>
            <select
              value={monitoringMethod}
              onChange={(e) => setMonitoringMethod(e.target.value as 'both' | 'agentless' | 'agent')}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="both">Agent + External Probe</option>
              <option value="agentless">Agentless Probe Only</option>
              <option value="agent">Internal Agent Only</option>
            </select>
            <input
              type="url"
              placeholder="Service URL (https://my-app.onrender.com)"
              value={serviceUrl}
              onChange={(e) => setServiceUrl(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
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
                    <p className="text-xs text-slate-400">
                      {n.cloud_provider.toUpperCase()} · {n.platform} · {n.hostname}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <NodeTypeBadge nodeType={n.node_type} />
                  <ProbeStatusBadge probeStatus={n.app_state || n.probe_status} />
                  <SourceBadge simulated={n.is_simulated} />
                  <StatusBadge status={n.status} />
                </div>
              </div>
              {n.service_url && <p className="mt-2 text-xs text-slate-400">Service URL: {n.service_url}</p>}
              {n.health_url && <p className="mt-1 text-xs text-slate-400">Health URL: {n.health_url}</p>}
              <p className="mt-1 text-xs text-slate-400">
                External: {n.app_state || n.probe_status} · Uptime: {n.uptime_percent != null ? `${n.uptime_percent}%` : '—'} ·{' '}
                Last OK: {n.last_success_probe_at ? new Date(n.last_success_probe_at).toLocaleTimeString() : 'Never'} ·{' '}
                Last Fail: {n.last_failure_probe_at ? new Date(n.last_failure_probe_at).toLocaleTimeString() : 'None'}
              </p>
              <p className="mt-1 text-xs">
                <span className="text-slate-400">Internal Agent: </span>
                <span className={n.telemetry_status === 'ACTIVE' ? 'text-emerald-400' : n.telemetry_status === 'STALE' ? 'text-amber-400' : 'text-slate-500 italic'}>
                  {n.telemetry_status === 'NOT_INSTALLED' ? 'Agent Not Installed' : n.telemetry_status}
                </span>
                {n.last_telemetry_at && (
                  <span className="text-slate-500"> · Last telemetry: {new Date(n.last_telemetry_at).toLocaleTimeString()}</span>
                )}
              </p>
              {editingId === n.id && (
                <div className="mt-3 space-y-2 rounded-lg border border-slate-700 bg-slate-900/70 p-3">
                  <input
                    type="url"
                    placeholder="Service URL"
                    value={editServiceUrl}
                    onChange={(e) => setEditServiceUrl(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <input
                    type="url"
                    placeholder="Health URL"
                    value={editHealthUrl}
                    onChange={(e) => setEditHealthUrl(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <input
                    type="text"
                    placeholder="Render Service ID"
                    value={editRenderId}
                    onChange={(e) => setEditRenderId(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <div className="flex gap-2">
                    <button onClick={() => handleSaveEdit(n.id)} className="rounded bg-sky-600 px-3 py-1 text-xs text-white">Save</button>
                    <button onClick={() => setEditingId(null)} className="rounded bg-slate-700 px-3 py-1 text-xs text-slate-200">Cancel</button>
                  </div>
                </div>
              )}
              <div className="mt-3 flex items-center justify-between gap-2">
                <p className="text-xs text-slate-500">
                  Last seen: {n.last_seen_at ? new Date(n.last_seen_at).toLocaleString() : 'Never'}
                </p>
                <div className="flex items-center gap-2">
                  {canOperate && (
                    <button
                      onClick={() => {
                        setEditingId(n.id)
                        setEditServiceUrl(n.service_url || '')
                        setEditHealthUrl(n.health_url || '')
                        setEditRenderId(n.render_service_id || '')
                      }}
                      className="inline-flex items-center gap-1 rounded bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-700"
                    >
                      <Edit3 className="h-3 w-3" /> Edit
                    </button>
                  )}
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
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
