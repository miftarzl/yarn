import React from 'react'

export default function DetectionTable({ detections, slotLabels, highlightedSlot }) {
  if (!detections || detections.length === 0) {
    return (
      <div className="rounded-lg border border-[#2A3544] bg-[#141A22] px-4 py-3 text-sm text-[#94A3B8]">
        Tidak ada gulungan benang yang terdeteksi pada gambar ini.
      </div>
    )
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-[#2A3544] bg-[#141A22]">
      <table className="w-full text-left text-xs">
        <thead className="bg-[#1C2530] text-[#94A3B8] uppercase tracking-wider border-b border-[#2A3544]">
          <tr>
            <th className="px-3 py-2.5">No</th>
            {slotLabels && <th className="px-3 py-2.5">Posisi Rak</th>}
            <th className="px-3 py-2.5">Status QC</th>
            <th className="px-3 py-2.5">Skor Gradasi</th>
            <th className="px-3 py-2.5">Confidence</th>
            <th className="px-3 py-2.5">Bounding Box</th>
            <th className="px-3 py-2.5">Delta Lab</th>
            <th className="px-3 py-2.5">Delta (G-R)/B</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#222C3A] tabular-nums">
          {detections.map((d, idx) => {
            const slot = slotLabels ? slotLabels[idx] : null
            const isHighlighted = highlightedSlot && slot === highlightedSlot
            const isPass = d.qc_status === 'PASS_QC'
            return (
              <tr
                key={idx}
                className={
                  isHighlighted
                    ? 'bg-[#F59E0B]/15'
                    : 'hover:bg-[#1E2631]/70 transition-colors'
                }
              >
                <td className="px-3 py-2 font-medium text-[#CBD5E1]">{idx + 1}</td>
                {slotLabels && (
                  <td className="px-3 py-2 font-mono text-[#F59E0B] font-semibold">{slot || '-'}</td>
                )}
                <td className="px-3 py-2">
                  <span
                    className={`inline-flex items-center px-2 py-0.5 rounded font-semibold text-[11px] ${
                      isPass
                        ? 'bg-[#22C55E]/20 text-[#4ADE80] border border-[#22C55E]/40'
                        : 'bg-[#FF453A]/20 text-[#FF6961] border border-[#FF453A]/40'
                    }`}
                  >
                    {d.qc_status}
                  </span>
                </td>
                <td className="px-3 py-2 text-[#F1F5F9]">{d.gradation_score?.toFixed(3)}</td>
                <td className="px-3 py-2 text-[#CBD5E1]">{d.confidence?.toFixed(3)}</td>
                <td className="px-3 py-2 font-mono text-[#94A3B8]">[{d.bbox?.join(', ')}]</td>
                <td className="px-3 py-2 text-[#CBD5E1]">{d.metrics?.sector_delta_ab}</td>
                <td className="px-3 py-2 text-[#CBD5E1]">{d.metrics?.sector_delta_gr}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
