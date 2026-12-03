import React, { useState } from 'react'
import { Lock, LogIn } from 'lucide-react'
import { apiUrl } from '../config'

export default function LoginPage({ health, onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const res = await fetch(apiUrl('/api/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Login gagal')
      onLogin(data.access_token, data.user)
    } catch (err) {
      setError(err.message || 'Gagal login')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#0F141A] text-[#F1F5F9] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#18202A] border border-[#2A3544] rounded-2xl p-6 space-y-6 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="w-2.5 h-10 rounded-full bg-[#F59E0B]" />
          <div>
            <h1 className="text-lg font-bold tracking-tight text-[#F1F5F9]">UV YARN QC — LOGIN</h1>
            <p className="text-xs text-[#94A3B8]">Garment Industrial Inspection System</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-[#CBD5E1]">Username</label>
            <input
              type="text"
              required
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="admin / operator"
              className="w-full bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3.5 py-2.5 text-sm text-[#F1F5F9]"
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-[#CBD5E1]">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3.5 py-2.5 text-sm text-[#F1F5F9]"
            />
          </div>

          {error && (
            <div className="rounded-lg bg-[#FF453A]/15 border border-[#FF453A]/40 px-3 py-2 text-xs text-[#FF6961]">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full inline-flex items-center justify-center gap-2 bg-[#F59E0B] hover:bg-[#D97706] disabled:opacity-50 text-[#0F141A] font-bold text-sm py-2.5 px-4 rounded-lg cursor-pointer transition-colors"
          >
            <LogIn className="w-4 h-4" />
            {busy ? 'Memverifikasi...' : 'Masuk'}
          </button>
        </form>

        <div className="pt-3 border-t border-[#2A3544] flex items-center justify-between text-[11px] text-[#94A3B8]">
          <span className="inline-flex items-center gap-1.5">
            <Lock className="w-3.5 h-3.5 text-[#F59E0B]" />
            Superadmin & Operator RBAC
          </span>
          <span className={health.db === 'connected' ? 'text-[#4ADE80]' : 'text-[#FF6961]'}>
            {health.db === 'connected' ? 'PostgreSQL OK' : 'PostgreSQL Error'}
          </span>
        </div>
      </div>
    </div>
  )
}
