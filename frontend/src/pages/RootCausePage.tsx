import { useEffect, useState } from 'react'
import { SearchCheck } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { IncidentItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SeverityBadge, StatusBadge } from '../components/Badges'

export function RootCausePage() {
  const { canOperate } = useAuth()
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    api
      .getIncidents()
      .then(setIncidents)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load RCA data'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const runRca = async (id: string) => {
    setError(null)
    try {
      await api.analyzeRca(id)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'RCA failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Root Cause Analysis (Rule-Based)"
        subtitle="4 deterministic rules with explicit rule-evidence output (score = rule_match_score, not statistical confidence)"
      />
      {error && <ErrorBanner message={error} />}

      {incidents.length === 0 ? (
        <EmptyState title="No incidents to analyze" subtitle="Incidents are auto-created when anomalies are detected." />
      ) : (
        <div className="space-y-4">
          {incidents.map((inc) => (
            <div key={inc.id} className="rounded-xl border border-slate-800 bg-[#111827] p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-white">{inc.title}</h3>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Rule: <span className="font-mono text-sky-300">{inc.root_cause_rule || 'Not analyzed'}</span> · Rule-Match Score:{' '}
                    <span className="font-mono text-white">{inc.root_cause_confidence ?? '—'}</span>
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <SeverityBadge severity={inc.severity} />
                  <StatusBadge status={inc.status} />
                  {canOperate && (
                    <button
                      onClick={() => runRca(inc.id)}
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-slate-700"
                    >
                      <SearchCheck className="h-3.5 w-3.5" /> Re-run RCA
                    </button>
                  )}
                </div>
              </div>
              {inc.root_cause_evidence && (
                <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-300">
                  {JSON.stringify(inc.root_cause_evidence, null, 2)}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
