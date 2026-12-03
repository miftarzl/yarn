import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { BarChart3, Camera, Upload, Users, SlidersHorizontal, LogOut } from 'lucide-react'
import { apiUrl } from './config'
import LoginPage from './components/LoginPage'
import MonitoringTab from './components/MonitoringTab'
import CameraStationTab from './components/CameraStationTab'
import UploadTab from './components/UploadTab'
import UsersTab from './components/UsersTab'

const ALL_TABS = [
  { id: 'monitoring', label: 'Monitoring & Riwayat', icon: BarChart3 },
  { id: 'camera', label: 'Stasiun 2 Kamera (Rak)', icon: Camera },
  { id: 'upload', label: 'Inspeksi Upload', icon: Upload },
  { id: 'users', label: 'Kelola Akun', icon: Users },
]

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('qc_token') || '')
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem('qc_user')
      return raw ? JSON.parse(raw) : null
    } catch {
      return null
    }
  })

  const [config, setConfig] = useState({
    default_threshold: 0.3,
    min_threshold: 0.1,
    max_threshold: 0.8,
    threshold_step: 0.02,
    rack_rows: [],
    rack_total_slots: 37,
    default_rack_id: '',
    roles: [],
  })
  const [activeTab, setActiveTab] = useState('')
  const [threshold, setThreshold] = useState(0.3)
  const [health, setHealth] = useState({ status: 'loading', db: 'checking', detail: '' })
  const [dailyData, setDailyData] = useState({ totals: { rack_count: 0, total: 0, pass_count: 0, fail_count: 0 }, daily: [] })
  const [history, setHistory] = useState([])
  const [samples, setSamples] = useState([])
  const [loading, setLoading] = useState(false)

  const handleLogout = useCallback(() => {
    localStorage.removeItem('qc_token')
    localStorage.removeItem('qc_user')
    setToken('')
    setUser(null)
  }, [])

  const authFetch = useCallback(
    async (path, opts = {}) => {
      const headers = { ...(opts.headers || {}), Authorization: `Bearer ${token}` }
      const res = await fetch(apiUrl(path), { ...opts, headers })
      if (res.status === 401) {
        handleLogout()
      }
      return res
    },
    [token, handleLogout],
  )

  const visibleTabs = useMemo(() => {
    if (!user) return []
    const allowed = user.allowed_tabs || (user.role === 'superadmin' ? ['monitoring', 'camera', 'upload', 'users'] : ['camera', 'upload'])
    return ALL_TABS.filter((t) => allowed.includes(t.id))
  }, [user])

  useEffect(() => {
    if (user && visibleTabs.length > 0 && !visibleTabs.some((t) => t.id === activeTab)) {
      setActiveTab(visibleTabs[0].id)
    }
  }, [user, visibleTabs, activeTab])

  const fetchAll = useCallback(async () => {
    setLoading(true)
    try {
      const [hRes, cRes] = await Promise.all([fetch(apiUrl('/api/health')), fetch(apiUrl('/api/config'))])
      const hJson = await hRes.json()
      setHealth(hJson)
      if (cRes.ok) {
        const cfg = await cRes.json()
        setConfig(cfg)
        setThreshold((prev) => (prev === 0.3 ? cfg.default_threshold : prev))
      }

      if (!token) return
      const meRes = await authFetch('/api/auth/me')
      if (!meRes.ok) return
      const me = await meRes.json()
      setUser(me)
      localStorage.setItem('qc_user', JSON.stringify(me))

      const sRes = await authFetch('/api/samples')
      if (sRes.ok) setSamples(await sRes.json())

      const allowed = me.allowed_tabs || []
      if (hJson.db === 'connected' && allowed.includes('monitoring')) {
        const [dRes, histRes] = await Promise.all([authFetch('/api/daily'), authFetch('/api/history')])
        if (dRes.ok) setDailyData(await dRes.json())
        if (histRes.ok) setHistory(await histRes.json())
      }
    } catch (err) {
      setHealth({ status: 'error', db: 'error', detail: err.message })
    } finally {
      setLoading(false)
    }
  }, [token, authFetch])

  useEffect(() => {
    fetchAll()
  }, [fetchAll])

  const handleLogin = (newToken, newUser) => {
    localStorage.setItem('qc_token', newToken)
    localStorage.setItem('qc_user', JSON.stringify(newUser))
    setToken(newToken)
    setUser(newUser)
    setActiveTab(newUser.role === 'superadmin' ? 'monitoring' : 'camera')
  }

  const handleSeedSamples = async (thr) => {
    setLoading(true)
    try {
      await authFetch(`/api/seed-samples?threshold=${thr}`, { method: 'POST' })
      await fetchAll()
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteRack = async (rackId) => {
    if (!rackId) return
    setLoading(true)
    try {
      await authFetch(`/api/history/rack/${encodeURIComponent(rackId)}`, { method: 'DELETE' })
      await fetchAll()
    } finally {
      setLoading(false)
    }
  }

  if (!token || !user) {
    return <LoginPage health={health} onLogin={handleLogin} />
  }

  return (
    <div className="min-h-screen bg-[#0F141A] text-[#F1F5F9]">
      <header className="sticky top-0 z-20 bg-[#141A22]/95 backdrop-blur border-b border-[#2A3544]">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-2.5 h-8 rounded-full bg-[#F59E0B]" />
            <div>
              <h1 className="text-base sm:text-lg font-bold tracking-tight text-[#F1F5F9]">
                UV YARN QC — GARMENT INSPECTION
              </h1>
              <p className="text-[11px] text-[#94A3B8]">
                {user.full_name} (<span className="text-[#F59E0B] font-semibold uppercase">{user.role}</span>)
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1.5 bg-[#0F141A] p-1 rounded-xl border border-[#2A3544]">
            {visibleTabs.map(({ id, label, icon: Icon }) => {
              const active = activeTab === id
              return (
                <button
                  key={id}
                  onClick={() => setActiveTab(id)}
                  className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold cursor-pointer transition-colors ${
                    active ? 'bg-[#F59E0B] text-[#0F141A]' : 'text-[#CBD5E1] hover:bg-[#1E2631]'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {label}
                </button>
              )
            })}
          </nav>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 text-xs bg-[#0F141A] border border-[#2A3544] rounded-lg px-3 py-1.5">
              <SlidersHorizontal className="w-3.5 h-3.5 text-[#F59E0B]" />
              <span className="text-[#94A3B8]">Gradasi:</span>
              <input
                type="range"
                min={config.min_threshold}
                max={config.max_threshold}
                step={config.threshold_step}
                value={threshold}
                onChange={(e) => setThreshold(parseFloat(e.target.value))}
                className="w-20 accent-[#F59E0B]"
              />
              <span className="font-mono font-bold text-[#F59E0B] tabular-nums">{threshold.toFixed(2)}</span>
            </div>

            <div
              title={health.detail}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold border ${
                health.db === 'connected'
                  ? 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/40'
                  : 'bg-[#FF453A]/15 text-[#FF6961] border-[#FF453A]/40'
              }`}
            >
              <span className={`w-2 h-2 rounded-full ${health.db === 'connected' ? 'bg-[#22C55E]' : 'bg-[#FF453A]'}`} />
              {health.db === 'connected' ? 'PostgreSQL OK' : 'PostgreSQL Error'}
            </div>

            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#18202A] hover:bg-[#FF453A]/20 border border-[#2A3544] hover:border-[#FF453A]/50 text-[#CBD5E1] hover:text-[#FF6961] cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" />
              Keluar
            </button>
          </div>
        </div>
      </header>

      {health.db === 'error' && (
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 pt-4">
          <div className="rounded-xl bg-[#FF453A]/15 border border-[#FF453A]/40 px-4 py-3 text-xs text-[#FF6961]">
            <strong>Koneksi PostgreSQL gagal:</strong> {health.detail}.
          </div>
        </div>
      )}

      <main className="max-w-[1440px] mx-auto px-4 sm:px-6 py-6">
        {activeTab === 'monitoring' && visibleTabs.some((t) => t.id === 'monitoring') && (
          <MonitoringTab
            dailyData={dailyData}
            history={history}
            rackRows={config.rack_rows}
            loading={loading}
            threshold={threshold}
            onRefresh={fetchAll}
            onSeedSamples={handleSeedSamples}
            onDeleteRack={handleDeleteRack}
          />
        )}
        {activeTab === 'camera' && (
          <CameraStationTab
            threshold={threshold}
            samples={samples}
            rackRows={config.rack_rows}
            defaultRackId={config.default_rack_id}
            authFetch={authFetch}
            onSaved={visibleTabs.some((t) => t.id === 'monitoring') ? fetchAll : undefined}
          />
        )}
        {activeTab === 'upload' && (
          <UploadTab
            threshold={threshold}
            samples={samples}
            defaultRackId={config.default_rack_id}
            authFetch={authFetch}
            onSaved={visibleTabs.some((t) => t.id === 'monitoring') ? fetchAll : undefined}
          />
        )}
        {activeTab === 'users' && visibleTabs.some((t) => t.id === 'users') && (
          <UsersTab authFetch={authFetch} currentUser={user} roles={config.roles} />
        )}
      </main>
    </div>
  )
}
