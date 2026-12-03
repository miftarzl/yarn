import React, { useEffect, useRef, useState } from 'react'
import { Camera, RotateCcw, Upload, Save, Check } from 'lucide-react'
import { apiUrl } from '../config'
import RackDiagram from './RackDiagram'
import DetectionTable from './DetectionTable'

function CameraPanel({ title, sideLabel, rackId, rackRows, threshold, samples, defaultSampleIdx, authFetch, onSaved }) {
  const [sourceMode, setSourceMode] = useState('sample')
  const [selectedSample, setSelectedSample] = useState('')
  const [uploadedFile, setUploadedFile] = useState(null)
  const [uploadedPreviewUrl, setUploadedPreviewUrl] = useState('')
  const [scanResult, setScanResult] = useState(null)
  const [savedRecord, setSavedRecord] = useState(null)
  const [busy, setBusy] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [selectedSlot, setSelectedSlot] = useState(null)

  const videoRef = useRef(null)
  const streamRef = useRef(null)

  useEffect(() => {
    if (samples.length > 0 && !selectedSample) {
      setSelectedSample(samples[Math.min(defaultSampleIdx, samples.length - 1)])
    }
  }, [samples, defaultSampleIdx, selectedSample])

  useEffect(() => {
    if (sourceMode !== 'webcam') {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
        streamRef.current = null
      }
      return
    }
    let cancelled = false
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: 'environment' } })
      .then((stream) => {
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop())
          return
        }
        streamRef.current = stream
        if (videoRef.current) videoRef.current.srcObject = stream
      })
      .catch(() => setError('Webcam tidak tersedia atau izin ditolak browser.'))

    return () => {
      cancelled = true
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
        streamRef.current = null
      }
    }
  }, [sourceMode])

  const handleUploadChange = (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploadedFile(file)
    setUploadedPreviewUrl(URL.createObjectURL(file))
    setError('')
  }

  const handleCapture = async () => {
    setBusy(true)
    setError('')
    setSavedRecord(null)
    try {
      let data
      if (sourceMode === 'sample') {
        const res = await authFetch('/api/inspect-sample', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            filename: selectedSample,
            rack_id: rackId,
            side: sideLabel,
            threshold,
          }),
        })
        if (!res.ok) throw new Error(await res.text())
        data = await res.json()
      } else if (sourceMode === 'upload') {
        if (!uploadedFile) throw new Error('Pilih file gambar terlebih dahulu.')
        const fd = new FormData()
        fd.append('file', uploadedFile)
        fd.append('rack_id', rackId)
        fd.append('side', sideLabel)
        fd.append('threshold', String(threshold))
        const res = await authFetch('/api/inspect', { method: 'POST', body: fd })
        if (!res.ok) throw new Error(await res.text())
        data = await res.json()
      } else {
        const video = videoRef.current
        if (!video || !video.videoWidth) throw new Error('Stream webcam belum siap.')
        const canvas = document.createElement('canvas')
        canvas.width = video.videoWidth
        canvas.height = video.videoHeight
        canvas.getContext('2d').drawImage(video, 0, 0)
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92))
        const fd = new FormData()
        fd.append('file', blob, `${sideLabel.replace(/\s+/g, '_').toLowerCase()}.jpg`)
        fd.append('rack_id', rackId)
        fd.append('side', sideLabel)
        fd.append('threshold', String(threshold))
        const res = await authFetch('/api/inspect', { method: 'POST', body: fd })
        if (!res.ok) throw new Error(await res.text())
        data = await res.json()
      }
      setScanResult(data)
      setSelectedSlot(null)
    } catch (err) {
      setError(err.message || 'Gagal mengambil gambar')
    } finally {
      setBusy(false)
    }
  }

  const handleSaveToHistory = async () => {
    if (!scanResult || savedRecord) return
    setSaving(true)
    setError('')
    try {
      const res = await authFetch('/api/inspections/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...scanResult, rack_id: rackId }),
      })
      if (!res.ok) throw new Error(await res.text())
      const saved = await res.json()
      setSavedRecord(saved)
      onSaved?.()
    } catch (err) {
      setError(err.message || 'Gagal menyimpan ke riwayat')
    } finally {
      setSaving(false)
    }
  }

  const totalSlots = rackRows.length > 0 ? rackRows.reduce((a, b) => a + b, 0) : 37
  const emptyCount = scanResult?.slot_states ? scanResult.slot_states.filter((s) => s === 'EMPTY').length : totalSlots

  return (
    <div className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold text-[#F1F5F9]">{title}</h3>
        <div className="inline-flex rounded-lg bg-[#11161D] p-1 border border-[#2A3544] text-xs">
          {[
            ['sample', 'Sampel'],
            ['upload', 'Upload'],
            ['webcam', 'Webcam'],
          ].map(([key, label]) => (
            <button
              key={key}
              onClick={() => {
                setSourceMode(key)
                setError('')
              }}
              className={`px-2.5 py-1 rounded-md font-medium cursor-pointer transition-colors ${
                sourceMode === key ? 'bg-[#F59E0B] text-[#0F141A] font-bold' : 'text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {sourceMode === 'sample' && (
        <select
          value={selectedSample}
          onChange={(e) => setSelectedSample(e.target.value)}
          className="w-full bg-[#11161D] border border-[#2A3544] rounded-lg px-3 py-2 text-xs text-[#F1F5F9]"
        >
          {samples.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      )}

      {sourceMode === 'upload' && (
        <label className="flex items-center justify-center gap-2 border border-dashed border-[#3B4A5E] hover:border-[#F59E0B] rounded-lg py-2.5 px-3 text-xs text-[#CBD5E1] cursor-pointer bg-[#11161D]">
          <Upload className="w-4 h-4 text-[#F59E0B]" />
          <span>{uploadedFile ? uploadedFile.name : 'Pilih file gambar kamera...'}</span>
          <input type="file" accept="image/*" onChange={handleUploadChange} className="hidden" />
        </label>
      )}

      {/* Camera Display Frame */}
      <div className="relative aspect-[5/3] w-full bg-[#0B0F14] border border-[#2A3544] rounded-lg overflow-hidden flex items-center justify-center">
        {scanResult ? (
          <img
            src={apiUrl(`/api/previews/${scanResult.preview_image}`)}
            alt={scanResult.source_image}
            className="w-full h-full object-contain"
          />
        ) : sourceMode === 'webcam' ? (
          <video ref={videoRef} autoPlay playsInline muted className="w-full h-full object-contain" />
        ) : sourceMode === 'upload' && uploadedPreviewUrl ? (
          <img src={uploadedPreviewUrl} alt="Preview" className="w-full h-full object-contain" />
        ) : sourceMode === 'sample' && selectedSample ? (
          <img
            src={apiUrl(`/api/samples/${encodeURIComponent(selectedSample)}`)}
            alt={selectedSample}
            className="w-full h-full object-contain"
          />
        ) : (
          <span className="text-xs text-[#64748B]">Pratinjau kamera belum tersedia</span>
        )}

        <span
          className={`absolute top-2.5 left-2.5 px-2 py-0.5 rounded text-[11px] font-bold tracking-wide ${
            savedRecord
              ? 'bg-[#22C55E] text-[#0F141A]'
              : scanResult
                ? 'bg-[#F59E0B] text-[#0F141A]'
                : 'bg-[#18202A]/90 text-[#F59E0B] border border-[#F59E0B]/40'
          }`}
        >
          {savedRecord ? 'TERSIMPAN' : scanResult ? 'HASIL SCAN (BELUM DISIMPAN)' : 'LIVE PREVIEW'}
        </span>
      </div>

      {/* Action Buttons: Ambil Gambar + Save ke Riwayat + Reset */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={handleCapture}
          disabled={busy || (sourceMode === 'sample' && !selectedSample)}
          className="flex-1 inline-flex items-center justify-center gap-2 bg-[#F59E0B] hover:bg-[#D97706] disabled:opacity-50 text-[#0F141A] font-bold text-sm py-2.5 px-4 rounded-lg cursor-pointer transition-colors"
        >
          <Camera className="w-4 h-4" />
          {busy ? 'Memproses...' : 'Ambil Gambar'}
        </button>

        <button
          onClick={handleSaveToHistory}
          disabled={!scanResult || !!savedRecord || saving}
          className={`inline-flex items-center justify-center gap-2 font-bold text-sm py-2.5 px-4 rounded-lg cursor-pointer transition-colors ${
            savedRecord
              ? 'bg-[#22C55E]/20 text-[#4ADE80] border border-[#22C55E]/40 cursor-default'
              : 'bg-[#22C55E] hover:bg-[#16A34A] disabled:opacity-40 text-[#0F141A]'
          }`}
        >
          {savedRecord ? <Check className="w-4 h-4" /> : <Save className="w-4 h-4" />}
          {savedRecord ? 'Tersimpan' : saving ? 'Menyimpan...' : 'Save ke Riwayat'}
        </button>

        <button
          onClick={() => {
            setScanResult(null)
            setSavedRecord(null)
            setSelectedSlot(null)
            setError('')
          }}
          disabled={!scanResult}
          className="inline-flex items-center justify-center gap-1.5 bg-[#11161D] hover:bg-[#222C3A] disabled:opacity-40 border border-[#2A3544] text-[#CBD5E1] text-xs font-medium py-2.5 px-3.5 rounded-lg cursor-pointer"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          Reset
        </button>
      </div>

      {error && (
        <div className="rounded-lg bg-[#FF453A]/15 border border-[#FF453A]/40 px-3 py-2 text-xs text-[#FF6961]">
          {error}
        </div>
      )}

      <div className="space-y-1.5">
        <div className="text-xs font-semibold text-[#CBD5E1]">Gambaran Posisi Rak ({sideLabel})</div>
        <RackDiagram
          slotStates={scanResult?.slot_states}
          rackRows={rackRows}
          selectedSlot={selectedSlot}
          onSelectSlot={(s) => setSelectedSlot(s === selectedSlot ? null : s)}
        />
      </div>

      {!scanResult ? (
        <p className="text-xs text-[#94A3B8] text-center py-1">
          Klik <strong className="text-[#F59E0B]">Ambil Gambar</strong> untuk scan, lalu klik{' '}
          <strong className="text-[#4ADE80]">Save ke Riwayat</strong> jika hasil sudah sesuai.
        </p>
      ) : (
        <>
          <div className="grid grid-cols-4 gap-2 text-center tabular-nums">
            <div className="bg-[#11161D] border border-[#2A3544] rounded-lg p-2.5">
              <div className="text-[11px] text-[#94A3B8]">Total Gulungan</div>
              <div className="text-xl font-bold text-[#F1F5F9]">{scanResult.total}</div>
            </div>
            <div className="bg-[#11161D] border border-[#22C55E]/30 rounded-lg p-2.5">
              <div className="text-[11px] text-[#4ADE80]">PASS QC</div>
              <div className="text-xl font-bold text-[#4ADE80]">{scanResult.pass_count}</div>
            </div>
            <div className="bg-[#11161D] border border-[#FF453A]/35 rounded-lg p-2.5">
              <div className="text-[11px] text-[#FF6961]">FAIL QC</div>
              <div className="text-xl font-bold text-[#FF6961]">{scanResult.fail_count}</div>
            </div>
            <div className="bg-[#11161D] border border-[#2A3544] rounded-lg p-2.5">
              <div className="text-[11px] text-[#94A3B8]">Kosong (X)</div>
              <div className="text-xl font-bold text-[#94A3B8]">{emptyCount}</div>
            </div>
          </div>

          <DetectionTable
            detections={scanResult.detections}
            slotLabels={scanResult.slot_labels}
            highlightedSlot={selectedSlot}
          />
        </>
      )}
    </div>
  )
}

export default function CameraStationTab({ threshold, samples, rackRows = [], defaultRackId = '', authFetch, onSaved }) {
  const [rackId, setRackId] = useState(defaultRackId)
  const [rackEpoch, setRackEpoch] = useState(0)
  const [savedSides, setSavedSides] = useState({ left: false, right: false })

  useEffect(() => {
    authFetch('/api/next-rack')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.next_rack_id) setRackId(d.next_rack_id)
      })
      .catch(() => {})
  }, [authFetch])

  const advanceNextRack = async () => {
    try {
      const res = await authFetch('/api/next-rack')
      if (res.ok) {
        const d = await res.json()
        if (d?.next_rack_id) setRackId(d.next_rack_id)
      }
    } catch {
      const m = rackId.match(/^RAK-(\d+)$/i)
      if (m) setRackId(`RAK-${String(Number(m[1]) + 1).padStart(2, '0')}`)
    }
    setSavedSides({ left: false, right: false })
    setRackEpoch((e) => e + 1)
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#18202A] border border-[#2A3544] rounded-xl px-4 py-3">
        <div>
          <h2 className="text-base font-semibold text-[#F1F5F9]">Stasiun Inspeksi 2 Kamera (Rak 2 Sisi)</h2>
          <p className="text-xs text-[#94A3B8]">
            Scan dahulu dengan <strong>Ambil Gambar</strong>, lalu klik <strong>Save ke Riwayat</strong> agar hanya data valid yang masuk ke dashboard.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs text-[#94A3B8]">Kode Rak:</label>
          <input
            value={rackId}
            onChange={(e) => setRackId(e.target.value)}
            className="bg-[#11161D] border border-[#2A3544] focus:border-[#F59E0B] focus:outline-none rounded-lg px-3 py-1.5 text-xs font-mono font-bold text-[#F59E0B] w-28"
          />
          <button
            onClick={advanceNextRack}
            className="bg-[#22C55E] hover:bg-[#16A34A] text-[#0F141A] font-bold text-xs px-3 py-1.5 rounded-lg cursor-pointer"
          >
            Rak Berikutnya (+1)
          </button>
        </div>
      </div>

      {savedSides.left && savedSides.right && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-[#22C55E]/15 border border-[#22C55E]/40 rounded-xl px-4 py-2.5 text-xs text-[#4ADE80]">
          <span>Kedua sisi untuk <strong>{rackId}</strong> sudah tersimpan ke riwayat.</span>
          <button
            onClick={advanceNextRack}
            className="bg-[#22C55E] hover:bg-[#16A34A] text-[#0F141A] font-bold px-3 py-1.5 rounded-lg cursor-pointer"
          >
            Lanjut ke Rak Berikutnya
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <CameraPanel
          key={`left-${rackEpoch}`}
          title="Kamera 1 — Sisi Kiri"
          sideLabel="Sisi Kiri"
          rackId={rackId}
          rackRows={rackRows}
          threshold={threshold}
          samples={samples}
          defaultSampleIdx={0}
          authFetch={authFetch}
          onSaved={() => {
            setSavedSides((s) => ({ ...s, left: true }))
            onSaved?.()
          }}
        />
        <CameraPanel
          key={`right-${rackEpoch}`}
          title="Kamera 2 — Sisi Kanan"
          sideLabel="Sisi Kanan"
          rackId={rackId}
          rackRows={rackRows}
          threshold={threshold}
          samples={samples}
          defaultSampleIdx={1}
          authFetch={authFetch}
          onSaved={() => {
            setSavedSides((s) => ({ ...s, right: true }))
            onSaved?.()
          }}
        />
      </div>
    </div>
  )
}
