import React, { useCallback, useEffect, useState } from 'react'
import { UserPlus, Trash2, Power } from 'lucide-react'

export default function UsersTab({ authFetch, currentUser }) {
  const [users, setUsers] = useState([])
  const [username, setUsername] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('operator')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState({ type: '', text: '' })

  const loadUsers = useCallback(async () => {
    try {
      const res = await authFetch('/api/users')
      if (res.ok) setUsers(await res.json())
    } catch {
      // handled by parent
    }
  }, [authFetch])

  useEffect(() => {
    loadUsers()
  }, [loadUsers])

  const handleCreate = async (e) => {
    e.preventDefault()
    setBusy(true)
    setMsg({ type: '', text: '' })
    try {
      const res = await authFetch('/api/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, full_name: fullName, password, role }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Gagal membuat akun')
      setUsername('')
      setFullName('')
      setPassword('')
      setRole('operator')
      setMsg({ type: 'ok', text: `Akun '${data.username}' (${data.role}) berhasil ditambahkan.` })
      await loadUsers()
    } catch (err) {
      setMsg({ type: 'err', text: err.message })
    } finally {
      setBusy(false)
    }
  }

  const handleToggle = async (u) => {
    const res = await authFetch(`/api/users/${u.id}/toggle`, { method: 'PATCH' })
    if (res.ok) loadUsers()
  }

  const handleDelete = async (u) => {
    const res = await authFetch(`/api/users/${u.id}`, { method: 'DELETE' })
    if (res.ok) loadUsers()
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div className="lg:col-span-4 bg-[#18202A] border border-[#2A3544] rounded-xl p-5 space-y-4">
        <div>
          <h2 className="text-base font-semibold text-[#F1F5F9]">Tambah Akun Operator / Admin</h2>
          <p className="text-xs text-[#94A3B8]">
            Akun <strong>operator</strong> hanya dapat mengakses halaman scan kamera dan upload.
          </p>
        </div>

        <form onSubmit={handleCreate} className="space-y-3">
          <div>
            <label className="block text-xs text-[#CBD5E1] mb-1">Username</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="mis. operator1"
              className="w-full bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3 py-2 text-xs text-[#F1F5F9]"
            />
          </div>
          <div>
            <label className="block text-xs text-[#CBD5E1] mb-1">Nama Lengkap</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="mis. Operator Shift 1"
              className="w-full bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3 py-2 text-xs text-[#F1F5F9]"
            />
          </div>
          <div>
            <label className="block text-xs text-[#CBD5E1] mb-1">Password</label>
            <input
              type="password"
              required
              minLength={4}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimal 4 karakter"
              className="w-full bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3 py-2 text-xs text-[#F1F5F9]"
            />
          </div>
          <div>
            <label className="block text-xs text-[#CBD5E1] mb-1">Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="w-full bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3 py-2 text-xs text-[#F1F5F9]"
            >
              <option value="operator">Operator (Hanya Scan)</option>
              <option value="superadmin">Superadmin (Akses Penuh)</option>
            </select>
          </div>

          {msg.text && (
            <div
              className={`rounded-lg px-3 py-2 text-xs border ${
                msg.type === 'ok'
                  ? 'bg-[#22C55E]/15 border-[#22C55E]/40 text-[#4ADE80]'
                  : 'bg-[#FF453A]/15 border-[#FF453A]/40 text-[#FF6961]'
              }`}
            >
              {msg.text}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full inline-flex items-center justify-center gap-2 bg-[#F59E0B] hover:bg-[#D97706] disabled:opacity-50 text-[#0F141A] font-bold text-xs py-2.5 px-4 rounded-lg cursor-pointer"
          >
            <UserPlus className="w-4 h-4" />
            {busy ? 'Menyimpan...' : 'Tambah Akun'}
          </button>
        </form>
      </div>

      <div className="lg:col-span-8 bg-[#18202A] border border-[#2A3544] rounded-xl p-5">
        <h3 className="text-base font-semibold text-[#F1F5F9] mb-3">Daftar Akun Terdaftar ({users.length})</h3>
        <div className="overflow-x-auto rounded-lg border border-[#2A3544] bg-[#141A22]">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#1C2530] text-[#94A3B8] uppercase border-b border-[#2A3544]">
              <tr>
                <th className="px-3 py-2.5">Username</th>
                <th className="px-3 py-2.5">Nama</th>
                <th className="px-3 py-2.5">Role</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#222C3A]">
              {users.map((u) => {
                const isSelf = u.id === currentUser?.id
                return (
                  <tr key={u.id} className="hover:bg-[#1E2631]/60">
                    <td className="px-3 py-2.5 font-mono font-semibold text-[#F1F5F9]">{u.username}</td>
                    <td className="px-3 py-2.5 text-[#CBD5E1]">{u.full_name}</td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                          u.role === 'superadmin'
                            ? 'bg-[#F59E0B]/20 text-[#F59E0B] border border-[#F59E0B]/40'
                            : 'bg-[#334155] text-[#CBD5E1]'
                        }`}
                      >
                        {u.role}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <span className={u.is_active ? 'text-[#4ADE80]' : 'text-[#FF6961]'}>
                        {u.is_active ? 'Aktif' : 'Nonaktif'}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right space-x-2">
                      {!isSelf && (
                        <>
                          <button
                            onClick={() => handleToggle(u)}
                            title={u.is_active ? 'Nonaktifkan' : 'Aktifkan'}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#18202A] border border-[#2A3544] hover:border-[#F59E0B] text-[#CBD5E1] cursor-pointer"
                          >
                            <Power className="w-3 h-3" />
                            {u.is_active ? 'Off' : 'On'}
                          </button>
                          <button
                            onClick={() => handleDelete(u)}
                            title="Hapus akun"
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#18202A] border border-[#2A3544] hover:border-[#FF453A] text-[#FF6961] cursor-pointer"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
