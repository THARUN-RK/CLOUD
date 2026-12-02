import { useEffect, useState } from 'react'
import { Download, FileBarChart2, FileText } from 'lucide-react'
import { api } from '../lib/api'
import type { FailureInjection, IncidentItem } from '../types/api'
import { EmptyState, ErrorBanner, LoadingCard, SectionHeader, SourceBadge } from '../components/Badges'

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

function buildMinimalPdf(lines: string[]): Blob {
  const escaped = lines.slice(0, 40).map((line) =>
    line.replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)')
  )
  const textOps = escaped
    .map((l, idx) => `BT /F1 10 Tf 40 ${760 - idx * 16} Td (${l}) Tj ET`)
    .join('\n')
  const stream = `${textOps}\n`
  const objs = [
    '1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n',
    '2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n',
    '3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n',
    `4 0 obj << /Length ${stream.length} >> stream\n${stream}endstream endobj\n`,
    '5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n',
  ]
  let pdf = '%PDF-1.4\n'
  const offsets: number[] = [0]
  for (const obj of objs) {
    offsets.push(pdf.length)
    pdf += obj
  }
  const xrefStart = pdf.length
  pdf += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`
  for (let i = 1; i <= objs.length; i++) {
    pdf += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`
  }
  pdf += `trailer << /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xrefStart}\n%%EOF`
  return new Blob([pdf], { type: 'application/pdf' })
}

export function ReportsPage() {
  const [injections, setInjections] = useState<FailureInjection[]>([])
  const [incidents, setIncidents] = useState<IncidentItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.getFailureInjections(), api.getIncidents()])
      .then(([inj, inc]) => {
        setInjections(inj)
        setIncidents(inc)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load reports'))
      .finally(() => setLoading(false))
  }, [])

  const exportCsv = () => {
    const header = ['record_type', 'id', 'name_or_type', 'target_or_status', 'is_simulated', 'started_or_created', 'ended_or_resolved']
    const rows: string[][] = [
      ...injections.map((i) => [
        'chaos_injection',
        i.id,
        i.injection_type,
        i.target_container,
        String(i.is_simulated),
        i.started_at,
        i.ended_at || '',
      ]),
      ...incidents.map((inc) => [
        'incident',
        inc.id,
        inc.title.replace(/,/g, ';'),
        inc.status,
        'false',
        inc.created_at,
        inc.resolved_at || '',
      ]),
    ]
    const csv = [header.join(','), ...rows.map((r) => r.map((v) => `"${v}"`).join(','))].join('\n')
    downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8;' }), 'cloudsentry_report.csv')
  }

  const exportPdf = () => {
    const lines = [
      'CloudSentry AI - Live System Report',
      `Generated: ${new Date().toISOString()}`,
      `Chaos Injections (SIMULATED): ${injections.length} | Incidents: ${incidents.length}`,
      '------------------------------------------------------------------------',
      ...injections.slice(0, 15).map(
        (i) => `[SIMULATED] ${i.injection_type} on ${i.target_container} (${i.started_at})`
      ),
      ...incidents.slice(0, 15).map(
        (inc) => `[INCIDENT] ${inc.status.toUpperCase()} | ${inc.severity} | ${inc.title}`
      ),
    ]
    downloadBlob(buildMinimalPdf(lines), 'cloudsentry_report.pdf')
  }

  if (loading) return <LoadingCard />
  if (error) return <ErrorBanner message={error} />

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Reports & Chaos Ground Truth"
        subtitle="Real CSV & PDF exports from live backend API data"
        right={
          <div className="flex items-center gap-2">
            <button
              onClick={exportCsv}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-slate-700"
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </button>
            <button
              onClick={exportPdf}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
            >
              <FileText className="h-3.5 w-3.5" /> Export PDF
            </button>
          </div>
        }
      />

      {injections.length === 0 ? (
        <EmptyState
          title="No chaos injections logged in current DB"
          subtitle="Trigger /chaos endpoints on sample services to record ground-truth runs."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Target Service</th>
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
