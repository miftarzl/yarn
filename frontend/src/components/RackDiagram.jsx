import React, { useMemo } from 'react'

function buildRackSlots(rackRows) {
  const slots = []
  const rowCount = rackRows.length
  const yStart = 0.12
  const yStep = rowCount > 1 ? 0.76 / (rowCount - 1) : 0
  rackRows.forEach((count, rIdx) => {
    const sy = yStart + rIdx * yStep
    const isNarrow = count === Math.min(...rackRows) && Math.min(...rackRows) !== Math.max(...rackRows)
    const [xStart, xSpan] = isNarrow ? [0.11, 0.78] : [0.07, 0.86]
    for (let cIdx = 0; cIdx < count; cIdx++) {
      const sx = count > 1 ? xStart + cIdx * (xSpan / (count - 1)) : 0.5
      slots.push({
        sx,
        sy,
        label: `B${rIdx + 1}-K${cIdx + 1}`,
      })
    }
  })
  return slots
}

export default function RackDiagram({ slotStates, rackRows = [], selectedSlot, onSelectSlot }) {
  const rows = rackRows.length > 0 ? rackRows : [7, 8, 7, 8, 7]
  const slots = useMemo(() => buildRackSlots(rows), [rows])
  const totalSlots = slots.length
  const states = slotStates && slotStates.length === totalSlots ? slotStates : Array(totalSlots).fill('EMPTY')
  const w = 900
  const h = 500
  const padX = 24
  const topY = 36
  const botY = h - 24
  const innerW = w - 2 * padX
  const innerH = botY - topY
  const radius = 30
  const yStep = rows.length > 1 ? 0.76 / (rows.length - 1) : 0

  return (
    <div className="bg-[#11161D] border border-[#2A3544] rounded-lg p-3">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto select-none">
        {/* Outer Rack Frame */}
        <rect
          x={padX}
          y={topY}
          width={innerW}
          height={innerH}
          rx={6}
          fill="#0F141A"
          stroke="#3B4A5E"
          strokeWidth={2}
        />

        {/* Horizontal Rack Bars */}
        {rows.map((_, rIdx) => {
          const ry = topY + (0.12 + rIdx * yStep) * innerH
          return (
            <line
              key={rIdx}
              x1={padX}
              y1={ry}
              x2={w - padX}
              y2={ry}
              stroke="#3B4A5E"
              strokeWidth={2}
            />
          )
        })}

        {/* Yarn Cone Positions */}
        {slots.map((slot, idx) => {
          const cx = padX + slot.sx * innerW
          const cy = topY + slot.sy * innerH
          const state = states[idx] || 'EMPTY'
          const isSelected = selectedSlot === slot.label

          let fill = '#1E2631'
          let stroke = '#64748B'
          if (state === 'PASS_QC') {
            fill = '#16A34A'
            stroke = '#4ADE80'
          } else if (state === 'FAIL_QC') {
            fill = '#DC2626'
            stroke = '#FF6961'
          }

          return (
            <g
              key={slot.label}
              onClick={() => onSelectSlot && onSelectSlot(slot.label)}
              className={onSelectSlot ? 'cursor-pointer' : ''}
            >
              <title>{`${slot.label}: ${state === 'EMPTY' ? 'Kosong' : state}`}</title>
              <circle
                cx={cx}
                cy={cy}
                r={radius}
                fill={fill}
                stroke={isSelected ? '#F59E0B' : stroke}
                strokeWidth={isSelected ? 4 : 2.5}
              />
              {state === 'EMPTY' && (
                <g stroke="#94A3B8" strokeWidth={3} strokeLinecap="round">
                  <line x1={cx - 12} y1={cy - 12} x2={cx + 12} y2={cy + 12} />
                  <line x1={cx - 12} y1={cy + 12} x2={cx + 12} y2={cy - 12} />
                </g>
              )}
            </g>
          )
        })}
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-3 mt-2 px-1 text-xs text-[#94A3B8]">
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-[#16A34A] border border-[#4ADE80]" />
            PASS QC
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-[#DC2626] border border-[#FF6961]" />
            FAIL QC (Gradasi)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-[#1E2631] border border-[#64748B] inline-flex items-center justify-center text-[9px] text-[#94A3B8] font-bold">
              ×
            </span>
            Kosong
          </span>
        </div>
        <span>
          {totalSlots} Posisi Rak ({rows.join('-')})
        </span>
      </div>
    </div>
  )
}
