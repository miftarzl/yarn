"""Rack slot mapping helpers shared by the API and Streamlit UI."""

from __future__ import annotations

import math

RACK_ROWS = (7, 8, 7, 8, 7)


def get_rack_slots() -> list[tuple[float, float, str]]:
    """Return normalized (x, y, label) coordinates for all 37 rack positions."""
    slots: list[tuple[float, float, str]] = []
    for r_idx, count in enumerate(RACK_ROWS):
        sy = 0.12 + r_idx * 0.19
        x_start, x_span = (0.11, 0.78) if count == 7 else (0.07, 0.86)
        for c_idx in range(count):
            sx = x_start + c_idx * (x_span / (count - 1))
            slots.append((sx, sy, f"B{r_idx + 1}-K{c_idx + 1}"))
    return slots


def map_detections_to_rack(
    detections: list[dict],
    img_w: int,
    img_h: int,
) -> tuple[list[str], list[str]]:
    """Greedily match detected bounding boxes 1-to-1 to the closest rack slots."""
    slots = get_rack_slots()
    slot_states = ["EMPTY"] * len(slots)
    if not detections or img_w <= 0 or img_h <= 0:
        return slot_states, []

    pairs: list[tuple[float, int, int]] = []
    for d_idx, det in enumerate(detections):
        x1, y1, x2, y2 = det["bbox"]
        cx = ((x1 + x2) / 2.0) / img_w
        cy = ((y1 + y2) / 2.0) / img_h
        for s_idx, (sx, sy, _) in enumerate(slots):
            pairs.append((math.hypot(cx - sx, cy - sy), d_idx, s_idx))

    pairs.sort(key=lambda item: item[0])
    used_dets: set[int] = set()
    used_slots: set[int] = set()
    det_slot_labels = ["-"] * len(detections)

    for _, d_idx, s_idx in pairs:
        if d_idx in used_dets or s_idx in used_slots:
            continue
        used_dets.add(d_idx)
        used_slots.add(s_idx)
        slot_states[s_idx] = detections[d_idx]["qc_status"]
        det_slot_labels[d_idx] = slots[s_idx][2]

    return slot_states, det_slot_labels
