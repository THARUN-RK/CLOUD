import { useEffect, useState } from 'react'
import { FileBarChart2 } from 'lucide-react'
import { api } from '../lib/api'
import type { FailureInjection } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge } from '../components/Badges'

export function ReportsPage() {
  const [injections, setInjections] = useState<FailureInjection[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .getFailureInjections()
      .then(setInjections)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load failure injection reports'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingCard />
  if (error) return <ErrorBanner message={error} />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Reports & Failure Injections"
        subtitle="Ground-truth failure injection logs persisted in backend API (see docs/evaluation/ for full ML & benchmark reports)"
      />

      {injections.length === 0 ? (
        <EmptyState
          title="No failure injections logged in current DB"
          subtitle="Run scripts/simulate_failure.py --confirm --run-benchmark to record ground-truth runs."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Target Container</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3">Started At</th>
                <th className="px-4 py-3">Ended At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {injections.map((inj) => (
                <tr key={inj.id} className="hover:bg-slate-900/40">
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">
                    <FileBarChart2 className="mr-1.5 inline h-3.5 w-3.5" />
                    {inj.injection_type}
                  </td>
                  <td className="px-4 py-3 text-xs text-white">{inj.target_container}</td>
                  <td className="px-4 py-3"><SourceBadge simulated={inj.is_simulated} /></td>
                  <td className="px-4 py-3 text-xs text-slate-400">{new Date(inj.started_at).toLocaleString()}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">
                    {inj.ended_at ? new Date(inj.ended_at).toLocaleString() : 'Active'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
