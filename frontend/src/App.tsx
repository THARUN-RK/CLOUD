import { useEffect, useState } from 'react'
import {
  Activity,
  AlertOctagon,
  BrainCircuit,
  CloudCog,
  Coins,
  FileBarChart2,
  LayoutDashboard,
  Loader2,
  LogOut,
  SearchCheck,
  Server,
  Settings,
  ShieldCheck,
  Wrench,
} from 'lucide-react'
import { AuthProvider, useAuth } from './context/AuthContext'
import { pingBackendHealth, subscribeBackendWaking } from './lib/api'
import { LoginPage } from './pages/LoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { InfrastructurePage } from './pages/InfrastructurePage'
import { CloudIntegrationsPage } from './pages/CloudIntegrationsPage'
import { LiveMonitoringPage } from './pages/LiveMonitoringPage'
import { AnomalyPage } from './pages/AnomalyPage'
import { RootCausePage } from './pages/RootCausePage'
import { SelfHealingPage } from './pages/SelfHealingPage'
import { IncidentsPage } from './pages/IncidentsPage'
import { OptimizationPage } from './pages/OptimizationPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'
import { LoadingCard } from './components/Badges'

type PageKey =
  | 'overview'
  | 'infrastructure'
  | 'integrations'
  | 'live'
  | 'anomaly'
  | 'rca'
  | 'healing'
  | 'incidents'
  | 'optimization'
  | 'reports'
  | 'settings'

const NAV_ITEMS: { key: PageKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'infrastructure', label: 'Infrastructure', icon: Server },
  { key: 'integrations', label: 'Cloud Integrations', icon: CloudCog },
  { key: 'live', label: 'Live Monitoring', icon: Activity },
  { key: 'anomaly', label: 'AI Anomaly Detection', icon: BrainCircuit },
  { key: 'rca', label: 'Root Cause', icon: SearchCheck },
  { key: 'healing', label: 'Self-Healing', icon: Wrench },
  { key: 'incidents', label: 'Incidents', icon: AlertOctagon },
  { key: 'optimization', label: 'Optimization', icon: Coins },
  { key: 'reports', label: 'Reports', icon: FileBarChart2 },
  { key: 'settings', label: 'Settings', icon: Settings },
]

function ColdStartBanner() {
  const [waking, setWaking] = useState(false)

  useEffect(() => {
    const unsub = subscribeBackendWaking(setWaking)
    return unsub
  }, [])

  useEffect(() => {
    if (!waking) return
    const timer = setInterval(() => {
      pingBackendHealth()
    }, 5000)
    return () => clearInterval(timer)
  }, [waking])

  if (!waking) return null

  return (
    <div className="flex items-center justify-between gap-3 border-b border-amber-500/40 bg-amber-500/15 px-4 py-2 text-xs text-amber-200">
      <div className="flex items-center gap-2">
        <Loader2 className="h-4 w-4 animate-spin text-amber-300" />
        <span>Backend waking up (Render cold start), retrying...</span>
      </div>
      <button
        onClick={() => pingBackendHealth()}
        className="rounded border border-amber-400/40 px-2.5 py-0.5 font-medium text-amber-100 hover:bg-amber-500/20"
      >
        Retry Now
      </button>
    </div>
  )
}

function Shell() {
  const { user, loading, logout } = useAuth()
  const [page, setPage] = useState<PageKey>('overview')
  const [selectedServiceId, setSelectedServiceId] = useState<string>('')

  const openServiceDetails = (nodeId: string) => {
    setSelectedServiceId(nodeId)
    setPage('live')
  }

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col bg-[#090d16]">
        <ColdStartBanner />
        <div className="flex flex-1 items-center justify-center">
          <LoadingCard label="Restoring session..." />
        </div>
      </div>
    )
  }

  if (!user) {
    return (
      <div className="flex min-h-screen flex-col bg-[#090d16]">
        <ColdStartBanner />
        <div className="flex-1">
          <LoginPage />
        </div>
      </div>
    )
  }

  const renderPage = () => {
    switch (page) {
      case 'overview':
        return <OverviewPage onOpenService={openServiceDetails} />
      case 'infrastructure':
        return <InfrastructurePage onOpenService={openServiceDetails} />
      case 'integrations':
        return <CloudIntegrationsPage />
      case 'live':
        return <LiveMonitoringPage initialNodeId={selectedServiceId} />
      case 'anomaly':
        return <AnomalyPage />
      case 'rca':
        return <RootCausePage />
      case 'healing':
        return <SelfHealingPage />
      case 'incidents':
        return <IncidentsPage />
      case 'optimization':
        return <OptimizationPage />
      case 'reports':
        return <ReportsPage />
      case 'settings':
        return <SettingsPage />
    }
  }

  return (
    <div className="flex min-h-screen bg-[#090d16] text-slate-100">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-800 bg-[#0d1320]">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
          <ShieldCheck className="h-6 w-6 text-sky-400" />
          <div>
            <p className="text-sm font-bold text-white">CloudSentry AI</p>
            <p className="text-[11px] text-slate-400">Hybrid Self-Healing</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              onClick={() => setPage(key)}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                page === key ? 'bg-sky-600/20 text-sky-300' : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-medium text-white">{user.username}</span>
            <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-sky-300">{user.role}</span>
          </div>
          <button
            onClick={logout}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <ColdStartBanner />
        <div className="p-6 lg:p-8">{renderPage()}</div>
      </main>
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  )
}
