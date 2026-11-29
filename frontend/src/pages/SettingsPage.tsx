import { useEffect, useState } from 'react'
import { Shield, Users } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { AuditLogEntry, Role, User } from '../types/api'
import { ErrorBanner, LoadingCard, SectionHeader } from '../components/Badges'

export function SettingsPage() {
  const { user, isAdmin } = useAuth()
  const [users, setUsers] = useState<User[]>([])
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([])
  const [pricing, setPricing] = useState<Record<string, unknown> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    const calls: Promise<unknown>[] = [api.getPricing().then(setPricing)]
    if (isAdmin) {
      calls.push(api.listUsers().then(setUsers))
      calls.push(api.getAuditLogs(30).then(setAuditLogs))
    }
    Promise.all(calls)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load settings'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [isAdmin])

  const changeRole = async (userId: string, role: Role) => {
    try {
      await api.updateUserRole(userId, role)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Role update failed')
    }
  }

  if (loading) return <LoadingCard />

  return (
    <div className="space-y-6">
      <SectionHeader title="Settings, RBAC & Audit Trail" subtitle="Account profile, assumed pricing config, and admin audit logs" />
      {error && <ErrorBanner message={error} />}

      <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-white">
          <Shield className="h-4 w-4 text-sky-400" /> Current Session
        </h2>
        <p className="text-sm text-slate-300">
          Username: <span className="font-semibold text-white">{user?.username}</span> · Role:{' '}
          <span className="rounded bg-sky-500/20 px-2 py-0.5 text-xs font-semibold uppercase text-sky-300">{user?.role}</span>
        </p>
      </div>

      {pricing && (
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="mb-2 text-sm font-semibold text-white">Configurable Assumed Pricing Table</h2>
          <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-300">{JSON.stringify(pricing, null, 2)}</pre>
        </div>
      )}

      {isAdmin && (
        <>
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
              <Users className="h-4 w-4 text-sky-400" /> User Role Management (Admin)
            </h2>
            <div className="space-y-2">
              {users.map((u) => (
                <div key={u.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 p-3 text-sm">
                  <div>
                    <span className="font-medium text-white">{u.username}</span>{' '}
                    <span className="text-xs text-slate-400">({u.email})</span>
                  </div>
                  <select
                    value={u.role}
                    onChange={(e) => changeRole(u.id, e.target.value as Role)}
                    className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                  >
                    <option value="viewer">viewer</option>
                    <option value="operator">operator</option>
                    <option value="admin">admin</option>
                  </select>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h2 className="mb-3 text-sm font-semibold text-white">Recent Audit Logs (Admin)</h2>
            <div className="max-h-72 overflow-y-auto space-y-1.5 text-xs">
              {auditLogs.map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded bg-slate-900/60 px-3 py-2">
                  <span className="font-mono text-sky-300">{a.action}</span>
                  <span className="text-slate-400">
                    HTTP {a.status_code} · {new Date(a.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
