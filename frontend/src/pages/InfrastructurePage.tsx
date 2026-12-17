import React, { useEffect, useState } from 'react'
import { Activity, Cloud, Edit3, Eye, Pause, Play, Plus, Server, Trash2 } from 'lucide-react'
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

export function InfrastructurePage({ onOpenService }: { onOpenService?: (nodeId: string) => void }) {
  const { canOperate } = useAuth()
  const [nodes, setNodes] = useState<NodeItem[]>([])
  const [hybrid, setHybrid] = useState<HybridSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showAddForm, setShowAddForm] = useState(false)

  const [name, setName] = useState('')
  const [hostname, setHostname] = useState('')
  const [cloudProvider, setCloudProvider] = useState('render')
  const [platform, setPlatform] = useState('web_service')
  const [monitoringMethod, setMonitoringMethod] = useState<'both' | 'agentless' | 'agent'>('both')
  const [env, setEnv] = useState('render')
  const [nodeType, setNodeType] = useState('RENDER_SERVICE')
  const [serviceUrl, setServiceUrl] = useState('')
  const [healthUrl, setHealthUrl] = useState('')
  const [renderServiceId, setRenderServiceId] = useState('')
  const [description, setDescription] = useState('')
  const [probeInterval, setProbeInterval] = useState(30)
  const [isSim, setIsSim] = useState(false)
  const [issuedKey, setIssuedKey] = useState<string | null>(null)

  const [editingId, setEditingId] = useState<string | null>(null)
  const [editHealthUrl, setEditHealthUrl] = useState('')
  const [editServiceUrl, setEditServiceUrl] = useState('')
  const [editRenderId, setEditRenderId] = useState('')
  const [editInterval, setEditInterval] = useState(30)
  const [editDescription, setEditDescription] = useState('')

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
    let derivedHost = hostname.trim()
    if (!derivedHost && serviceUrl) {
      try {
        derivedHost = new URL(serviceUrl).hostname
      } catch {
        derivedHost = name.trim()
      }
    }
    try {
      const res = await api.registerNode({
        name,
        hostname: derivedHost || name,
        environment: env,
        cloud_provider: cloudProvider,
        platform,
        monitoring_method: monitoringMethod,
        node_type: nodeType,
        service_url: serviceUrl || null,
        health_url: healthUrl || null,
        render_service_id: renderServiceId || null,
        description: description || null,
        probe_interval_seconds: probeInterval,
        is_simulated: isSim,
      })
      setIssuedKey(res.api_key)
      setName('')
      setHostname('')
      setServiceUrl('')
      setHealthUrl('')
      setRenderServiceId('')
      setDescription('')
      setProbeInterval(30)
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
        probe_interval_seconds: editInterval,
        description: editDescription || null,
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

  const handleTogglePause = async (node: NodeItem) => {
    setError(null)
    try {
      if (node.is_paused) {
        await api.resumeNode(node.id)
      } else {
        await api.pauseNode(node.id)
      }
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed')
    }
  }

  const handleDelete = async (node: NodeItem) => {
    if (!window.confirm(`Delete service "${node.name}" and all its monitoring history?`)) return
    setError(null)
    try {
      await api.deleteNode(node.id)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Multi-Service Infrastructure Inventory"
        subtitle="Register and monitor multiple web applications across Render, Cloud Providers, Containers & Custom URLs"
        right={
          canOperate ? (
            <button
              onClick={() => setShowAddForm((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-sky-500"
            >
              <Plus className="h-4 w-4" /> {showAddForm ? 'Close Form' : 'Add Service'}
            </button>
          ) : undefined
        }
      />

      {error && <ErrorBanner message={error} />}

      {hybrid && (
        <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 p-4 text-xs text-teal-200">
          <Cloud className="mr-2 inline h-4 w-4 text-teal-300" />
          <strong>Fleet Summary:</strong> {nodes.length} registered service(s) ({hybrid.local_count} Render/Local,{' '}
          {hybrid.external_count ?? 0} External/Multi-Cloud).
        </div>
      )}

      {canOperate && (showAddForm || nodes.length === 0) && (
        <form onSubmit={handleRegister} className="rounded-xl border border-slate-800 bg-[#111827] p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Plus className="h-4 w-4 text-sky-400" /> Register Web Service
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              placeholder="Service Name (e.g. billing-api)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <select
              value={cloudProvider}
              onChange={(e) => {
                const cp = e.target.value
                setCloudProvider(cp)
                setEnv(cp === 'render' ? 'render' : cp === 'aws' ? 'aws' : 'production')
                setNodeType(cp === 'render' ? 'RENDER_SERVICE' : cp === 'docker' ? 'CONTAINER' : cp === 'kubernetes' ? 'KUBERNETES' : 'EXTERNAL_CLOUD')
              }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="render">Render</option>
              <option value="aws">AWS</option>
              <option value="gcp">Google Cloud</option>
              <option value="azure">Azure</option>
              <option value="vercel">Vercel</option>
              <option value="netlify">Netlify</option>
              <option value="railway">Railway</option>
              <option value="flyio">Fly.io</option>
              <option value="digitalocean">DigitalOcean</option>
              <option value="docker">Docker</option>
              <option value="kubernetes">Kubernetes</option>
              <option value="custom">Custom URL</option>
            </select>
            <select
              value={env}
              onChange={(e) => setEnv(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="production">production</option>
              <option value="render">render</option>
              <option value="staging">staging</option>
              <option value="dev">dev</option>
              <option value="external">external</option>
              <option value="aws">aws</option>
            </select>
            <input
              type="url"
              required
              placeholder="Application URL (https://my-app.onrender.com)"
              value={serviceUrl}
              onChange={(e) => setServiceUrl(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="url"
              placeholder="Health Check URL (defaults to <app-url>/health)"
              value={healthUrl}
              onChange={(e) => setHealthUrl(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              placeholder="Hostname (auto-filled from URL if blank)"
              value={hostname}
              onChange={(e) => setHostname(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <select
              value={monitoringMethod}
              onChange={(e) => setMonitoringMethod(e.target.value as 'both' | 'agentless' | 'agent')}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              <option value="both">External Probe + Internal Agent</option>
              <option value="agentless">External Probe Only</option>
              <option value="agent">Internal Agent Only</option>
            </select>
            <input
              type="number"
              min={5}
              max={3600}
              value={probeInterval}
              onChange={(e) => setProbeInterval(Number(e.target.value) || 30)}
              placeholder="Interval (sec, default 30)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              placeholder="Optional Provider Service ID (e.g. srv-...)"
              value={renderServiceId}
              onChange={(e) => setRenderServiceId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              placeholder="Optional Description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="sm:col-span-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input type="checkbox" checked={isSim} onChange={(e) => setIsSim(e.target.checked)} />
                Simulated
              </label>
              <button type="submit" className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500">
                Register Service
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
        <EmptyState title="No services registered" subtitle="Click Add Service above to begin monitoring." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {nodes.map((n) => (
            <div key={n.id} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Server className="h-5 w-5 text-sky-400" />
                  <div>
                    <button
                      onClick={() => onOpenService?.(n.id)}
                      className="text-left text-sm font-semibold text-white hover:text-sky-300"
                    >
                      {n.name}
                    </button>
                    <p className="text-xs text-slate-400">
                      {n.cloud_provider.toUpperCase()} · {n.environment} · every {n.probe_interval_seconds}s
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <NodeTypeBadge nodeType={n.node_type} />
                  {n.is_paused ? (
                    <span className="rounded-full border border-slate-600 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">PAUSED</span>
                  ) : (
                    <ProbeStatusBadge probeStatus={n.app_state || n.probe_status} />
                  )}
                  <SourceBadge simulated={n.is_simulated} />
                  <StatusBadge status={n.status} />
                </div>
              </div>

              {n.description && <p className="mt-2 text-xs text-slate-300">{n.description}</p>}
              {n.service_url && <p className="mt-1 text-xs text-slate-400">App URL: {n.service_url}</p>}
              {n.health_url && <p className="mt-0.5 text-xs text-slate-400">Health URL: {n.health_url}</p>}
              <p className="mt-1 text-xs text-slate-400">
                Uptime: {n.uptime_percent != null ? `${n.uptime_percent}%` : '—'} ·{' '}
                Last OK: {n.last_success_probe_at ? new Date(n.last_success_probe_at).toLocaleTimeString() : 'Never'} ·{' '}
                Last Fail: {n.last_failure_probe_at ? new Date(n.last_failure_probe_at).toLocaleTimeString() : 'None'}
              </p>
              <p className="mt-1 text-xs">
                <span className="text-slate-400">Internal Agent: </span>
                <span className={n.telemetry_status === 'ACTIVE' ? 'text-emerald-400' : n.telemetry_status === 'STALE' ? 'text-amber-400' : 'text-slate-500 italic'}>
                  {n.telemetry_status === 'NOT_INSTALLED' ? 'Agent Not Installed' : n.telemetry_status}
                </span>
              </p>

              {editingId === n.id && (
                <div className="mt-3 space-y-2 rounded-lg border border-slate-700 bg-slate-900/70 p-3">
                  <input
                    type="url"
                    placeholder="Application URL"
                    value={editServiceUrl}
                    onChange={(e) => setEditServiceUrl(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <input
                    type="url"
                    placeholder="Health Check URL"
                    value={editHealthUrl}
                    onChange={(e) => setEditHealthUrl(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      placeholder="Provider Service ID"
                      value={editRenderId}
                      onChange={(e) => setEditRenderId(e.target.value)}
                      className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                    />
                    <input
                      type="number"
                      min={5}
                      max={3600}
                      value={editInterval}
                      onChange={(e) => setEditInterval(Number(e.target.value) || 30)}
                      className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                  <input
                    type="text"
                    placeholder="Description"
                    value={editDescription}
                    onChange={(e) => setEditDescription(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <div className="flex gap-2">
                    <button onClick={() => handleSaveEdit(n.id)} className="rounded bg-sky-600 px-3 py-1 text-xs text-white">Save</button>
                    <button onClick={() => setEditingId(null)} className="rounded bg-slate-700 px-3 py-1 text-xs text-slate-200">Cancel</button>
                  </div>
                </div>
              )}

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-slate-500">
                  Last checked: {n.last_probe_at ? new Date(n.last_probe_at).toLocaleTimeString() : 'Never'}
                </p>
                <div className="flex flex-wrap items-center gap-1.5">
                  {onOpenService && (
                    <button
                      onClick={() => onOpenService(n.id)}
                      className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      <Eye className="h-3 w-3" /> Details
                    </button>
                  )}
                  {canOperate && (
                    <>
                      <button
                        onClick={() => {
                          setEditingId(n.id)
                          setEditServiceUrl(n.service_url || '')
                          setEditHealthUrl(n.health_url || '')
                          setEditRenderId(n.render_service_id || '')
                          setEditInterval(n.probe_interval_seconds)
                          setEditDescription(n.description || '')
                        }}
                        className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-xs text-slate-300 hover:bg-slate-700"
                      >
                        <Edit3 className="h-3 w-3" /> Edit
                      </button>
                      <button
                        onClick={() => handleTogglePause(n)}
                        className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-xs text-amber-300 hover:bg-slate-700"
                      >
                        {n.is_paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
                        {n.is_paused ? 'Resume' : 'Pause'}
                      </button>
                      {n.health_url && !n.is_paused && (
                        <button
                          onClick={() => handleProbe(n.id)}
                          className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-xs text-sky-300 hover:bg-slate-700"
                        >
                          <Activity className="h-3 w-3" /> Probe
                        </button>
                      )}
                      <button
                        onClick={() => handleDelete(n)}
                        className="inline-flex items-center gap-1 rounded bg-rose-950/60 px-2 py-1 text-xs text-rose-300 hover:bg-rose-900/60"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </>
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
