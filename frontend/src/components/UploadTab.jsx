import React, { useEffect, useState } from 'react'
import { Upload, Play, Save, Check } from 'lucide-react'
import { apiUrl } from '../config'
import DetectionTable from './DetectionTable'

export default function UploadTab({ threshold, samples, defaultRackId = '', authFetch, onSaved }) {
  const [rackId, setRackId] = useState(defaultRackId)
  const [results, setResults] = useState([])
  const [savedMap, setSavedMap] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    authFetch('/api/next-rack')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.next_rack_id) setRackId(d.next_rack_id)
      })
      .catch(() => {})
  }, [authFetch])

  const handleFiles = async (e) => {
    const files = Array.from(e.target.files || [])
    if (files.length === 0) return
    setBusy(true)
    setError('')
    setSavedMap({})
    try {
      const out = []
      for (const file of files) {
        const fd = new FormData()
        fd.append('file', file)
        fd.append('rack_id', rackId)
        fd.append('side', 'Upload')
        fd.append('threshold', String(threshold))
        const res = await authFetch('/api/inspect', { method: 'POST', body: fd })
        if (!res.ok) throw new Error(await res.text())
        out.push(await res.json())
      }
      setResults(out)
    } catch (err) {
      setError(err.message || 'Gagal memproses upload')
    } finally {
      setBusy(false)
    }
  }

  const handleSampleTest = async (filename) => {
    if (!filename) return
    setBusy(true)
    setError('')
    setSavedMap({})
    try {
      const res = await authFetch('/api/inspect-sample', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename, rack_id: rackId, side: 'Upload', threshold }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data = await res.json()
      setResults([data])
    } catch (err) {
      setError(err.message || 'Gagal memproses sampel')
    } finally {
      setBusy(false)
    }
  }

  const handleSaveOne = async (r) => {
    if (savedMap[r.preview_image]) return
    setError('')
    try {
      const res = await authFetch('/api/inspections/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...r, rack_id: rackId }),
      })
      if (!res.ok) throw new Error(await res.text())
      setSavedMap((prev) => ({ ...prev, [r.preview_image]: true }))
      const nextRes = await authFetch('/api/next-rack')
      if (nextRes.ok) {
        const d = await nextRes.json()
        if (d?.next_rack_id) setRackId(d.next_rack_id)
      }
      onSaved?.()
    } catch (err) {
      setError(err.message || 'Gagal menyimpan hasil')
    }
  }

  const grandTotal = results.reduce((a, r) => a + r.total, 0)
  const grandPass = results.reduce((a, r) => a + r.pass_count, 0)
  const grandFail = results.reduce((a, r) => a + r.fail_count, 0)

  return (
    <div className="space-y-6">
      <div className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[#F1F5F9]">Inspeksi Upload Gambar Manual / Batch</h2>
            <p className="text-xs text-[#94A3B8]">
              Scan gambar terlebih dahulu, lalu klik <strong>Save ke Riwayat</strong> pada hasil yang ingin disimpan ke PostgreSQL.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs text-[#94A3B8]">Kode Rak:</label>
            <input
              value={rackId}
              onChange={(e) => setRackId(e.target.value)}
              className="bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3 py-1.5 text-xs font-mono font-bold text-[#F59E0B] w-28"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="flex flex-col items-center justify-center gap-2 border-2 border-dashed border-[#3B4A5E] hover:border-[#F59E0B] rounded-xl p-6 cursor-pointer bg-[#11161D] transition-colors">
            <Upload className="w-6 h-6 text-[#F59E0B]" />
            <span className="text-sm font-medium text-[#F1F5F9]">
              {busy ? 'Sedang memproses...' : 'Klik untuk Upload Gambar (Multi-file)'}
            </span>
            <span className="text-xs text-[#94A3B8]">Format: JPG, JPEG, PNG, WEBP</span>
            <input type="file" accept="image/*" multiple onChange={handleFiles} disabled={busy} className="hidden" />
          </label>

          <div className="flex flex-col justify-center gap-2 border border-[#2A3544] rounded-xl p-5 bg-[#11161D]">
            <span className="text-xs font-semibold text-[#CBD5E1]">Atau Uji Cepat dari Folder sample/</span>
            <div className="flex gap-2">
              <select
                id="quick-sample-select"
                defaultValue={samples[0] || ''}
                className="flex-1 bg-[#18202A] border border-[#2A3544] rounded-lg px-3 py-2 text-xs text-[#F1F5F9]"
              >
                {samples.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <button
                onClick={() => handleSampleTest(document.getElementById('quick-sample-select')?.value)}
                disabled={busy || samples.length === 0}
                className="inline-flex items-center gap-1.5 bg-[#F59E0B] hover:bg-[#D97706] text-[#0F141A] font-bold text-xs px-4 py-2 rounded-lg cursor-pointer"
              >
                <Play className="w-3.5 h-3.5" />
                Scan
              </button>
            </div>
          </div>
        </div>

        {error && (
          <div className="rounded-lg bg-[#FF453A]/15 border border-[#FF453A]/40 px-3 py-2 text-xs text-[#FF6961]">
            {error}
          </div>
        )}
      </div>

      {results.length > 0 && (
        <div className="space-y-4">
          <div className="grid grid-cols-3 gap-4 tabular-nums">
            <div className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4">
              <div className="text-xs text-[#94A3B8]">Total Gulungan</div>
              <div className="text-2xl font-bold text-[#F1F5F9]">{grandTotal}</div>
            </div>
            <div className="bg-[#18202A] border border-[#22C55E]/30 rounded-xl p-4">
              <div className="text-xs text-[#4ADE80]">PASS QC</div>
              <div className="text-2xl font-bold text-[#4ADE80]">{grandPass}</div>
            </div>
            <div className="bg-[#18202A] border border-[#FF453A]/35 rounded-xl p-4">
              <div className="text-xs text-[#FF6961]">FAIL QC</div>
              <div className="text-2xl font-bold text-[#FF6961]">{grandFail}</div>
            </div>
          </div>

          {results.map((r) => {
            const isSaved = !!savedMap[r.preview_image]
            return (
              <div key={r.preview_image} className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold">
                  <span className="text-[#F1F5F9]">{r.source_image}</span>
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-xs tabular-nums">
                      Total: {r.total} | <span className="text-[#4ADE80]">PASS: {r.pass_count}</span> |{' '}
                      <span className="text-[#FF6961]">FAIL: {r.fail_count}</span>
                    </span>
                    <button
                      onClick={() => handleSaveOne(r)}
                      disabled={isSaved}
                      className={`inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-lg cursor-pointer ${
                        isSaved
                          ? 'bg-[#22C55E]/20 text-[#4ADE80] border border-[#22C55E]/40 cursor-default'
                          : 'bg-[#22C55E] hover:bg-[#16A34A] text-[#0F141A]'
                      }`}
                    >
                      {isSaved ? <Check className="w-3.5 h-3.5" /> : <Save className="w-3.5 h-3.5" />}
                      {isSaved ? 'Tersimpan' : 'Save ke Riwayat'}
                    </button>
                  </div>
                </div>
                <div className="bg-[#11161D] border border-[#2A3544] rounded-lg p-2 flex justify-center">
                  <img src={apiUrl(`/api/previews/${r.preview_image}`)} alt={r.source_image} className="max-h-96 object-contain" />
                </div>
                <DetectionTable detections={r.detections} />
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
