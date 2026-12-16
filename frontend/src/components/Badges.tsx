import { AlertTriangle, CheckCircle2, Loader2, ShieldAlert } from 'lucide-react'

export function SourceBadge({ simulated }: { simulated: boolean }) {
  return simulated ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-semibold text-amber-300 border border-amber-500/30">
      SIMULATED
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300 border border-emerald-500/30">
      REAL
    </span>
  )
}

export function SeverityBadge({ severity }: { severity: string }) {
  const styles: Record<string, string> = {
    critical: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
    high: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
    medium: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    low: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${styles[severity] || styles.low}`}>
      {severity}
    </span>
  )
}

export function NodeTypeBadge({ nodeType }: { nodeType: string }) {
  const styles: Record<string, string> = {
    RENDER_API: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    RENDER_SERVICE: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
    EXTERNAL_CLOUD: 'bg-teal-500/15 text-teal-300 border-teal-500/30',
    AWS: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[nodeType] || styles.RENDER_SERVICE}`}>
      {nodeType}
    </span>
  )
}

export function ProbeStatusBadge({ probeStatus }: { probeStatus: string }) {
  const styles: Record<string, string> = {
    HEALTHY: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    DEGRADED: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
    'SLEEPING/COLD_START': 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    UNREACHABLE: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  }
  const label = probeStatus === 'SLEEPING/COLD_START' ? 'Waking Up (Cold Start)' : probeStatus
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[probeStatus] || styles.HEALTHY}`}>
      {label}
    </span>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    online: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    verified: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    resolved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    open: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    failed: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    acknowledged: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    pending_approval: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    approved: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
    executing: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    proposed: 'bg-slate-500/20 text-slate-300 border-slate-500/40',
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[status] || styles.proposed}`}>
      {status}
    </span>
  )
}

export function LoadingCard({ label = 'Loading live data from API...' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 rounded-xl border border-slate-800 bg-[#111827] p-10 text-slate-400">
      <Loader2 className="h-5 w-5 animate-spin text-sky-400" />
      <span className="text-sm">{label}</span>
    </div>
  )
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
      <ShieldAlert className="h-5 w-5 shrink-0 text-rose-400" />
      <span>{message}</span>
    </div>
  )
}

export function EmptyState({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-[#111827]/60 p-10 text-center">
      <AlertTriangle className="mb-2 h-6 w-6 text-slate-500" />
      <p className="text-sm font-medium text-slate-300">{title}</p>
      <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
    </div>
  )
}

export function SectionHeader({ title, subtitle, right }: { title: string; subtitle: string; right?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="text-xl font-semibold text-white">{title}</h1>
        <p className="mt-0.5 text-sm text-slate-400">{subtitle}</p>
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  )
}

export { CheckCircle2 }
