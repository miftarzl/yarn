import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  Database,
  Layers,
  CheckCircle2,
  AlertTriangle,
  Trash2,
  RefreshCw,
  Maximize2,
  X,
  ZoomIn,
  ZoomOut,
  RotateCcw,
} from 'lucide-react'
import { apiUrl } from '../config'
import RackDiagram from './RackDiagram'
import DetectionTable from './DetectionTable'

function BarChartCard({ title, data, series }) {
  const maxVal = useMemo(() => {
    if (!data || data.length === 0) return 1
    return Math.max(
      1,
      ...data.map((d) => series.reduce((acc, s) => acc + (Number(d[s.key]) || 0), 0)),
    )
  }, [data, series])

  return (
    <div className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-[#F1F5F9]">{title}</h3>
        <div className="flex items-center gap-3 text-xs text-[#94A3B8]">
          {series.map((s) => (
            <span key={s.key} className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: s.color }} />
              {s.label}
            </span>
          ))}
        </div>
      </div>

      {data.length === 0 ? (
        <div className="h-44 flex items-center justify-center text-xs text-[#64748B]">
          Belum ada data grafik harian.
        </div>
      ) : (
        <div className="h-48 flex items-end gap-3 pt-4 pb-1 px-2 border-b border-[#2A3544] overflow-x-auto">
          {data.map((row) => {
            const totalRow = series.reduce((acc, s) => acc + (Number(row[s.key]) || 0), 0)
            return (
              <div key={row.date} className="flex-1 min-w-[54px] flex flex-col items-center gap-1.5 h-full justify-end">
                <span className="text-[11px] font-mono text-[#CBD5E1] tabular-nums">{totalRow}</span>
                <div className="w-full max-w-[44px] flex flex-col-reverse rounded-t overflow-hidden bg-[#11161D]" style={{ height: '130px' }}>
                  {series.map((s) => {
                    const val = Number(row[s.key]) || 0
                    const pct = (val / maxVal) * 100
                    return (
                      <div
                        key={s.key}
                        title={`${row.date} — ${s.label}: ${val}`}
                        style={{ height: `${pct}%`, backgroundColor: s.color }}
                        className="w-full transition-all"
                      />
                    )
                  })}
                </div>
                <span className="text-[11px] font-mono text-[#94A3B8]">{row.date.slice(5)}</span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function MonitoringTab({
  dailyData,
  history,
  rackRows = [],
  loading,
  threshold,
  onRefresh,
  onSeedSamples,
  onDeleteRack,
}) {
  const [dateFilter, setDateFilter] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const [selectedSlot, setSelectedSlot] = useState(null)
  const [fullscreenImg, setFullscreenImg] = useState(null)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const dragRef = useRef(null)

  const openFullscreen = (imgObj) => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
    setFullscreenImg(imgObj)
  }

  useEffect(() => {
    if (!fullscreenImg) return
    const onKey = (e) => {
      if (e.key === 'Escape') setFullscreenImg(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [fullscreenImg])

  const filteredHistory = useMemo(() => {
    if (!dateFilter) return history
    return history.filter((h) => h.date === dateFilter)
  }, [history, dateFilter])

  const filteredDaily = useMemo(() => {
    if (!dateFilter) return dailyData.daily || []
    return (dailyData.daily || []).filter((d) => d.date === dateFilter)
  }, [dailyData, dateFilter])

  const totals = useMemo(() => {
    if (!dateFilter) {
      return dailyData.totals || { rack_count: 0, total: 0, pass_count: 0, fail_count: 0 }
    }
    return filteredDaily.reduce(
      (acc, d) => ({
        rack_count: acc.rack_count + d.rack_count,
        total: acc.total + d.total,
        pass_count: acc.pass_count + d.pass_count,
        fail_count: acc.fail_count + d.fail_count,
      }),
      { rack_count: 0, total: 0, pass_count: 0, fail_count: 0 },
    )
  }, [dailyData, filteredDaily, dateFilter])

  const selectedRecord = useMemo(() => {
    if (filteredHistory.length === 0) return null
    return filteredHistory.find((r) => r.id === selectedId) || filteredHistory[0]
  }, [filteredHistory, selectedId])

  const allDates = useMemo(() => (dailyData.daily || []).map((d) => d.date), [dailyData])

  return (
    <div className="space-y-6">
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#F1F5F9]">Monitoring Pemeriksaan Harian & Riwayat</h2>
          <p className="text-xs text-[#94A3B8]">
            Rekap jumlah rak, total gulungan diperiksa, status PASS/FAIL per hari, serta detail hasil tiap inspeksi.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
            className="bg-[#18202A] border border-[#2A3544] rounded-lg px-3 py-2 text-xs text-[#F1F5F9] focus:outline-none focus:border-[#F59E0B]"
          >
            <option value="">Semua Tanggal</option>
            {allDates.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 bg-[#18202A] hover:bg-[#222C3A] border border-[#2A3544] rounded-lg px-3 py-2 text-xs font-medium text-[#F1F5F9] cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          <button
            onClick={() => onSeedSamples(threshold)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 bg-[#F59E0B] hover:bg-[#D97706] text-[#0F141A] rounded-lg px-3 py-2 text-xs font-bold cursor-pointer"
          >
            <Database className="w-3.5 h-3.5" />
            Muat Contoh (sample/)
          </button>

          {selectedRecord && (
            <button
              onClick={() => onDeleteRack(selectedRecord.rack_id)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 bg-[#18202A] hover:bg-[#FF453A]/20 border border-[#2A3544] hover:border-[#FF453A]/50 rounded-lg px-3 py-2 text-xs font-medium text-[#FF6961] cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Hapus Rak {selectedRecord.rack_id}
            </button>
          )}
        </div>
      </div>

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>Jumlah Rak Diperiksa</span>
            <Layers className="w-4 h-4 text-[#F59E0B]" />
          </div>
          <div className="mt-2 text-3xl font-bold tabular-nums text-[#F1F5F9]">{totals.rack_count}</div>
        </div>

        <div className="bg-[#18202A] border border-[#2A3544] rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>Total Gulungan Diperiksa</span>
            <Database className="w-4 h-4 text-[#CBD5E1]" />
          </div>
          <div className="mt-2 text-3xl font-bold tabular-nums text-[#F1F5F9]">{totals.total}</div>
        </div>

        <div className="bg-[#18202A] border border-[#22C55E]/30 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[#4ADE80]">
            <span>PASS QC (Seragam)</span>
            <CheckCircle2 className="w-4 h-4 text-[#22C55E]" />
          </div>
          <div className="mt-2 text-3xl font-bold tabular-nums text-[#4ADE80]">{totals.pass_count}</div>
        </div>

        <div className="bg-[#18202A] border border-[#FF453A]/35 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[#FF6961]">
            <span>FAIL QC (Gradasi)</span>
            <AlertTriangle className="w-4 h-4 text-[#FF453A]" />
          </div>
          <div className="mt-2 text-3xl font-bold tabular-nums text-[#FF6961]">{totals.fail_count}</div>
        </div>
      </div>

      {/* Daily Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <BarChartCard
          title="Grafik Gulungan Diperiksa per Hari (PASS vs FAIL)"
          data={filteredDaily}
          series={[
            { key: 'pass_count', label: 'PASS QC', color: '#22C55E' },
            { key: 'fail_count', label: 'FAIL QC', color: '#FF453A' },
          ]}
        />
        <BarChartCard
          title="Grafik Jumlah Rak Diperiksa per Hari"
          data={filteredDaily}
          series={[{ key: 'rack_count', label: 'Jumlah Rak', color: '#F59E0B' }]}
        />
      </div>

      {/* History List & Detail Inspector */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-5 bg-[#18202A] border border-[#2A3544] rounded-xl p-4">
          <h3 className="text-sm font-semibold text-[#F1F5F9] mb-3">
            Riwayat Tiap Pemeriksaan ({filteredHistory.length})
          </h3>
          {filteredHistory.length === 0 ? (
            <div className="text-xs text-[#94A3B8] py-8 text-center">
              Belum ada riwayat. Klik <strong>Muat Contoh (sample/)</strong> atau lakukan inspeksi di tab Kamera / Upload.
            </div>
          ) : (
            <div className="overflow-y-auto max-h-[540px] divide-y divide-[#222C3A]">
              {filteredHistory.map((item) => {
                const active = selectedRecord?.id === item.id
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setSelectedId(item.id)
                      setSelectedSlot(null)
                    }}
                    className={`w-full text-left px-3 py-3 transition-colors cursor-pointer rounded-lg my-0.5 ${
                      active ? 'bg-[#F59E0B]/15 border border-[#F59E0B]/50' : 'hover:bg-[#1E2631]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[#F59E0B]">
                        {item.rack_id} • {item.side}
                      </span>
                      <span className="text-[11px] font-mono text-[#94A3B8]">
                        {item.timestamp.replace('T', ' ')}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-2 text-xs">
                      <span className="text-[#CBD5E1] truncate">
                        {item.source_image} <span className="text-[#64748B]">({item.inspected_by || 'admin'})</span>
                      </span>
                      <span className="tabular-nums shrink-0 font-mono">
                        <span className="text-[#F1F5F9]">Tot:{item.total}</span>{' '}
                        <span className="text-[#4ADE80]">P:{item.pass_count}</span>{' '}
                        <span className="text-[#FF6961]">F:{item.fail_count}</span>
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <div className="xl:col-span-7 bg-[#18202A] border border-[#2A3544] rounded-xl p-4 space-y-4">
          <h3 className="text-sm font-semibold text-[#F1F5F9]">Detail Hasil Pemeriksaan</h3>
          {!selectedRecord ? (
            <div className="text-xs text-[#94A3B8] py-12 text-center">
              Pilih salah satu pemeriksaan dari daftar riwayat untuk melihat hasil bounding box dan posisi rak.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#94A3B8] bg-[#11161D] border border-[#2A3544] rounded-lg px-3 py-2">
                <span>
                  <strong className="text-[#F1F5F9]">{selectedRecord.rack_id}</strong> ({selectedRecord.side}) —{' '}
                  {selectedRecord.source_image}
                </span>
                <span className="font-mono">{selectedRecord.timestamp.replace('T', ' ')}</span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="relative bg-[#11161D] border border-[#2A3544] rounded-lg p-2 flex items-center justify-center group">
                  <img
                    src={apiUrl(`/api/images/${selectedRecord.annotated_image}`)}
                    alt={selectedRecord.source_image}
                    onClick={() =>
                      openFullscreen({
                        src: apiUrl(`/api/images/${selectedRecord.annotated_image}`),
                        title: `${selectedRecord.rack_id} (${selectedRecord.side}) — ${selectedRecord.source_image}`,
                      })
                    }
                    className="max-h-72 w-auto object-contain rounded cursor-zoom-in"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      openFullscreen({
                        src: apiUrl(`/api/images/${selectedRecord.annotated_image}`),
                        title: `${selectedRecord.rack_id} (${selectedRecord.side}) — ${selectedRecord.source_image}`,
                      })
                    }
                    title="Lihat Full Screen"
                    className="absolute top-2.5 right-2.5 inline-flex items-center gap-1 bg-[#18202A]/90 hover:bg-[#F59E0B] text-[#F1F5F9] hover:text-[#0F141A] border border-[#2A3544] rounded-lg px-2.5 py-1.5 text-[11px] font-semibold cursor-pointer transition-colors"
                  >
                    <Maximize2 className="w-3.5 h-3.5" />
                    Full Screen
                  </button>
                </div>
                <RackDiagram
                  slotStates={selectedRecord.slot_states}
                  rackRows={rackRows}
                  selectedSlot={selectedSlot}
                  onSelectSlot={(s) => setSelectedSlot(s === selectedSlot ? null : s)}
                />
              </div>

              <DetectionTable
                detections={selectedRecord.detections}
                slotLabels={selectedRecord.slot_labels}
                highlightedSlot={selectedSlot}
              />
            </>
          )}
        </div>
      </div>

      {fullscreenImg && (
        <div
          onClick={() => setFullscreenImg(null)}
          className="fixed inset-0 z-50 bg-black/90 backdrop-blur-sm flex flex-col items-center justify-center p-4 select-none"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-6xl flex flex-wrap items-center justify-between gap-2 mb-3 px-2"
          >
            <span className="text-sm font-semibold text-[#F1F5F9]">{fullscreenImg.title}</span>
            <div className="flex items-center gap-2">
              <div className="inline-flex items-center gap-1 bg-[#18202A] border border-[#2A3544] rounded-lg p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))}
                  title="Zoom Out"
                  className="p-1.5 rounded hover:bg-[#222C3A] text-[#CBD5E1] cursor-pointer"
                >
                  <ZoomOut className="w-4 h-4" />
                </button>
                <span className="px-2 font-mono font-bold text-[#F59E0B] tabular-nums min-w-[48px] text-center">
                  {Math.round(zoom * 100)}%
                </span>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))}
                  title="Zoom In"
                  className="p-1.5 rounded hover:bg-[#222C3A] text-[#CBD5E1] cursor-pointer"
                >
                  <ZoomIn className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setZoom(1)
                    setPan({ x: 0, y: 0 })
                  }}
                  title="Reset Zoom"
                  className="p-1.5 rounded hover:bg-[#222C3A] text-[#94A3B8] hover:text-[#F1F5F9] cursor-pointer"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              </div>
              <button
                type="button"
                onClick={() => setFullscreenImg(null)}
                className="inline-flex items-center gap-1.5 bg-[#18202A] hover:bg-[#FF453A]/20 border border-[#2A3544] hover:border-[#FF453A]/50 text-[#F1F5F9] hover:text-[#FF6961] rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <X className="w-4 h-4" />
                Tutup (Esc)
              </button>
            </div>
          </div>
          <div
            onClick={(e) => e.stopPropagation()}
            onWheel={(e) => {
              e.preventDefault()
              const delta = e.deltaY < 0 ? 0.25 : -0.25
              setZoom((z) => Math.min(4, Math.max(0.5, +(z + delta).toFixed(2))))
            }}
            onMouseDown={(e) => {
              if (zoom <= 1) return
              dragRef.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }
            }}
            onMouseMove={(e) => {
              if (!dragRef.current) return
              setPan({ x: e.clientX - dragRef.current.x, y: e.clientY - dragRef.current.y })
            }}
            onMouseUp={() => {
              dragRef.current = null
            }}
            onMouseLeave={() => {
              dragRef.current = null
            }}
            className="w-full max-w-[95vw] h-[85vh] overflow-hidden flex items-center justify-center rounded-lg border border-[#2A3544] bg-[#0B0F14]"
          >
            <img
              src={fullscreenImg.src}
              alt={fullscreenImg.title}
              draggable={false}
              style={{
                transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                cursor: zoom > 1 ? 'grab' : 'default',
              }}
              className="max-h-full max-w-full object-contain transition-transform duration-75"
            />
          </div>
        </div>
      )}
    </div>
  )
}
