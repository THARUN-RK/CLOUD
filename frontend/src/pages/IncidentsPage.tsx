import { useEffect, useState } from 'react'
import { Check, CheckCheck, Clock } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { IncidentItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SeverityBadge, StatusBadge } from '../components/Badges'

export function IncidentsPage() {
  const { canOperate } = useAuth()
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [selected, setSelected] = useState<IncidentItem | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    api
      .getIncidents()
      .then(setIncidents)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load incidents'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const openDetail = async (id: string) => {
    try {
      const detail = await api.getIncidentDetail(id)
      setSelected(detail)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load incident detail')
    }
  }

  const handleAction = async (id: string, kind: 'ack' | 'resolve') => {
    setError(null)
    try {
      if (kind === 'ack') await api.acknowledgeIncident(id, 'Acknowledged from UI')
      else await api.resolveIncident(id, 'Resolved from UI')
      load()
      if (selected?.id === id) openDetail(id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader title="Incidents & Lifecycle" subtitle="open → acknowledged → resolved with full timeline" />
      {error && <ErrorBanner message={error} />}

      {incidents.length === 0 ? (
        <EmptyState title="No incidents" subtitle="System is healthy with no recorded incidents." />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {incidents.map((inc) => (
              <div
                key={inc.id}
                onClick={() => openDetail(inc.id)}
                className={`cursor-pointer rounded-xl border p-4 transition ${
                  selected?.id === inc.id ? 'border-sky-500 bg-sky-500/5' : 'border-slate-800 bg-[#111827] hover:border-slate-700'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-white">{inc.title}</h3>
                  <div className="flex items-center gap-2">
                    <SeverityBadge severity={inc.severity} />
                    <StatusBadge status={inc.status} />
                  </div>
                </div>
                <p className="mt-1 text-xs text-slate-400">{inc.description}</p>
                {canOperate && inc.status !== 'resolved' && (
                  <div className="mt-3 flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                    {inc.status === 'open' && (
                      <button
                        onClick={() => handleAction(inc.id, 'ack')}
                        className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-3 py-1 text-xs font-medium text-white hover:bg-amber-500"
                      >
                        <Check className="h-3.5 w-3.5" /> Acknowledge
                      </button>
                    )}
                    <button
                      onClick={() => handleAction(inc.id, 'resolve')}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-500"
                    >
                      <CheckCheck className="h-3.5 w-3.5" /> Resolve
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
              <Clock className="h-4 w-4 text-sky-400" /> Incident Timeline
            </h2>
            {!selected ? (
              <p className="text-xs text-slate-500">Select an incident to inspect its timeline.</p>
            ) : (
              <div className="space-y-3">
                {(selected.timeline || []).map((t) => (
                  <div key={t.id} className="border-l-2 border-sky-500/40 pl-3">
                    <p className="text-xs font-semibold uppercase text-sky-300">{t.event_type}</p>
                    <p className="text-xs text-slate-200">{t.message}</p>
                    <p className="text-[11px] text-slate-500">{new Date(t.created_at).toLocaleString()}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
