import React, { useEffect, useState } from 'react'
import { CloudCog, KeyRound, Plus, RefreshCw, Search, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { CloudIntegration, ProviderCapabilities } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader } from '../components/Badges'

function IntegrationStatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    CONNECTED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    NOT_CONNECTED: 'bg-slate-500/20 text-slate-300 border-slate-500/40',
    NOT_TESTED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    ERROR: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${styles[status] || styles.NOT_CONNECTED}`}>
      {status}
    </span>
  )
}

export function CloudIntegrationsPage() {
  const { canOperate } = useAuth()
  const [providers, setProviders] = useState<ProviderCapabilities[]>([])
  const [integrations, setIntegrations] = useState<CloudIntegration[]>([])
  const [discovered, setDiscovered] = useState<Record<string, Array<{ resource_id: string; name: string; platform: string; status: string }>>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [provider, setProvider] = useState('render')
  const [authMethod, setAuthMethod] = useState('api_token')
  const [apiToken, setApiToken] = useState('')
  const [awsRoleArn, setAwsRoleArn] = useState('')
  const [azureTenantId, setAzureTenantId] = useState('')
  const [azureClientId, setAzureClientId] = useState('')
  const [azureSecret, setAzureSecret] = useState('')
  const [gcpSaJson, setGcpSaJson] = useState('')

  const load = () => {
    setLoading(true)
    Promise.all([api.getProviders(), api.getIntegrations()])
      .then(([p, i]) => {
        setProviders(p)
        setIntegrations(i)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load integrations'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const selectedProvider = providers.find((p) => p.provider === provider)

  const handleConnect = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    const credentials: Record<string, string> = {}
    if (provider === 'aws') {
      if (awsRoleArn) credentials.role_arn = awsRoleArn
      if (apiToken) credentials.access_key_id = apiToken
    } else if (provider === 'azure') {
      credentials.tenant_id = azureTenantId
      credentials.client_id = azureClientId
      credentials.client_secret = azureSecret
    } else if (provider === 'gcp') {
      credentials.service_account_json = gcpSaJson
    } else {
      credentials.api_token = apiToken
    }

    try {
      await api.createIntegration({ name, provider, auth_method: authMethod, credentials })
      setName('')
      setApiToken('')
      setAwsRoleArn('')
      setAzureSecret('')
      setGcpSaJson('')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Integration failed')
    }
  }

  const handleDiscover = async (id: string) => {
    setError(null)
    try {
      const res = await api.discoverIntegration(id)
      setDiscovered((prev) => ({ ...prev, [id]: res.discovered }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Discovery failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Cloud Account Integrations"
        subtitle="Connect AWS, GCP, Azure, Render, Vercel, Netlify, Railway, Fly.io & DigitalOcean with encrypted credentials at rest"
      />

      {error && <ErrorBanner message={error} />}

      {canOperate && (
        <form onSubmit={handleConnect} className="rounded-xl border border-slate-800 bg-[#111827] p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Plus className="h-4 w-4 text-sky-400" /> Connect Cloud Provider (Least-Privilege)
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              placeholder="Integration name (e.g. prod-vercel)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <select
              value={provider}
              onChange={(e) => {
                const p = e.target.value
                setProvider(p)
                const cap = providers.find((item) => item.provider === p)
                if (cap && cap.auth_methods.length > 0) setAuthMethod(cap.auth_methods[0])
              }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              {providers.map((p) => (
                <option key={p.provider} value={p.provider}>
                  {p.display_name}
                </option>
              ))}
            </select>
            <select
              value={authMethod}
              onChange={(e) => setAuthMethod(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              {(selectedProvider?.auth_methods || ['api_token']).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          {provider === 'aws' ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <input
                type="text"
                placeholder="IAM Role ARN (arn:aws:iam::...)"
                value={awsRoleArn}
                onChange={(e) => setAwsRoleArn(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
              <input
                type="password"
                placeholder="Or Temporary Access Key ID"
                value={apiToken}
                onChange={(e) => setApiToken(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
            </div>
          ) : provider === 'azure' ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <input
                type="text"
                placeholder="Tenant ID"
                value={azureTenantId}
                onChange={(e) => setAzureTenantId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
              <input
                type="text"
                placeholder="Client ID"
                value={azureClientId}
                onChange={(e) => setAzureClientId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
              <input
                type="password"
                placeholder="Client Secret"
                value={azureSecret}
                onChange={(e) => setAzureSecret(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
            </div>
          ) : provider === 'gcp' ? (
            <textarea
              rows={3}
              placeholder="Paste GCP Service Account JSON (encrypted at rest; never logged)"
              value={gcpSaJson}
              onChange={(e) => setGcpSaJson(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-mono text-white"
            />
          ) : (
            <input
              type="password"
              placeholder={`${selectedProvider?.display_name || provider} API Token (encrypted at rest)`}
              value={apiToken}
              onChange={(e) => setApiToken(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
          )}

          {selectedProvider && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-400">
              <KeyRound className="mr-1.5 inline h-3.5 w-3.5 text-sky-400" />
              <strong>Least-privilege permissions:</strong> {selectedProvider.least_privilege_permissions.join(', ')} ·{' '}
              Restart supported: <strong>{selectedProvider.supports_restart ? 'Yes' : 'No (read/probe only)'}</strong>
            </div>
          )}

          <button type="submit" className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500">
            Save & Verify Integration
          </button>
        </form>
      )}

      {integrations.length === 0 ? (
        <EmptyState title="No cloud integrations connected" subtitle="Connect a provider above to discover services and enable provider-level operations." />
      ) : (
        <div className="space-y-4">
          {integrations.map((intg) => (
            <div key={intg.id} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <CloudCog className="h-5 w-5 text-sky-400" />
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-white">{intg.name}</h3>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] uppercase text-sky-300">{intg.provider}</span>
                      <IntegrationStatusBadge status={intg.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      Auth: {intg.auth_method} {intg.last_error ? `· ${intg.last_error}` : ''}
                    </p>
                  </div>
                </div>
                {canOperate && (
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => api.testIntegration(intg.id).then(load)}
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Test
                    </button>
                    <button
                      onClick={() => handleDiscover(intg.id)}
                      className="inline-flex items-center gap-1 rounded-lg bg-sky-600/20 px-3 py-1.5 text-xs text-sky-300 hover:bg-sky-600/30"
                    >
                      <Search className="h-3.5 w-3.5" /> Discover
                    </button>
                    <button
                      onClick={() => api.deleteIntegration(intg.id).then(load)}
                      className="inline-flex items-center gap-1 rounded-lg bg-rose-600/20 px-3 py-1.5 text-xs text-rose-300 hover:bg-rose-600/30"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Disconnect
                    </button>
                  </div>
                )}
              </div>
              {discovered[intg.id] && (
                <div className="mt-3 rounded-lg bg-slate-950 p-3 text-xs text-slate-300">
                  <p className="mb-1 font-semibold text-slate-400">Discovered Resources ({discovered[intg.id].length}):</p>
                  {discovered[intg.id].length === 0 ? (
                    <p className="text-slate-500">No resources returned (verify credentials or permissions).</p>
                  ) : (
                    <ul className="space-y-1">
                      {discovered[intg.id].map((r) => (
                        <li key={r.resource_id}>
                          <span className="font-mono text-sky-300">{r.name}</span> ({r.platform}) · id={r.resource_id} · {r.status}
                        </li>
                      ))}
                    </ul>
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
