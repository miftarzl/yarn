"""Shared QC helpers, rack mapping/rendering, and inspection history store."""

from __future__ import annotations

from datetime import datetime
import json
import math
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2
import numpy as np
import streamlit as st

from model import IMAGE_EXTS, YarnQCDetector, draw_detections

ROOT_DIR = Path(__file__).resolve().parent
RACK_ROWS = (7, 8, 7, 8, 7)


def get_history_dir() -> Path:
    env = os.environ.get("BENANG_HISTORY_DIR")
    return Path(env) if env else (ROOT_DIR / "history")


def decode_uploaded_image(raw_bytes: bytes) -> np.ndarray | None:
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def summarize_detections(detections: list[dict]) -> tuple[int, int, int]:
    total = len(detections)
    n_pass = sum(1 for d in detections if d["qc_status"] == "PASS_QC")
    return total, n_pass, total - n_pass


def build_detection_rows(detections: list[dict], slot_labels: list[str] | None = None) -> list[dict]:
    rows = []
    for idx, d in enumerate(detections, start=1):
        row: dict[str, Any] = {"No": idx}
        if slot_labels is not None:
            row["Posisi Rak"] = slot_labels[idx - 1]
        row.update(
            {
                "Status QC": d["qc_status"],
                "Skor Gradasi": d["gradation_score"],
                "Confidence": d["confidence"],
                "Bounding Box [x1,y1,x2,y2]": str(d["bbox"]),
                "Delta Lab": d["metrics"]["sector_delta_ab"],
                "Delta (G-R)/B": d["metrics"]["sector_delta_gr"],
            }
        )
        rows.append(row)
    return rows


@st.cache_resource
def load_detector(weights_path: str | None, threshold: float) -> YarnQCDetector:
    w = weights_path.strip() if weights_path and weights_path.strip() else None
    return YarnQCDetector(weights=w, gradation_threshold=threshold)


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


def render_rack_diagram(slot_states: list[str]) -> np.ndarray:
    """Draw the 5-row staggered rack schematic (Green=PASS, Red=FAIL, X=Empty) as RGB."""
    w, h = 960, 560
    canvas = np.full((h, w, 3), 255, dtype=np.uint8)
    slots = get_rack_slots()

    pad_x, top_y, bot_y = 22, 48, h - 22
    inner_w = w - 2 * pad_x
    inner_h = bot_y - top_y

    cv2.rectangle(canvas, (pad_x, top_y), (w - pad_x, bot_y), (65, 65, 65), 2)
    for r_idx in range(len(RACK_ROWS)):
        ry = int(round(top_y + (0.12 + r_idx * 0.19) * inner_h))
        cv2.line(canvas, (pad_x, ry), (w - pad_x, ry), (85, 85, 85), 2)

    radius = 33
    for (sx, sy, _), state in zip(slots, slot_states):
        px = int(round(pad_x + sx * inner_w))
        py = int(round(top_y + sy * inner_h))

        if state == "PASS_QC":
            cv2.circle(canvas, (px, py), radius, (34, 197, 94), -1, cv2.LINE_AA)
            cv2.circle(canvas, (px, py), radius, (21, 128, 61), 2, cv2.LINE_AA)
        elif state == "FAIL_QC":
            cv2.circle(canvas, (px, py), radius, (239, 68, 68), -1, cv2.LINE_AA)
            cv2.circle(canvas, (px, py), radius, (185, 28, 28), 2, cv2.LINE_AA)
        else:
            cv2.circle(canvas, (px, py), radius, (245, 246, 248), -1, cv2.LINE_AA)
            cv2.circle(canvas, (px, py), radius, (120, 120, 120), 2, cv2.LINE_AA)
            off = 14
            cv2.line(canvas, (px - off, py - off), (px + off, py + off), (90, 90, 90), 3, cv2.LINE_AA)
            cv2.line(canvas, (px - off, py + off), (px + off, py - off), (90, 90, 90), 3, cv2.LINE_AA)

    return canvas


def load_history(history_dir: Path | None = None) -> list[dict[str, Any]]:
    hdir = history_dir or get_history_dir()
    log_file = hdir / "inspections.json"
    if not log_file.exists():
        return []
    try:
        data = json.loads(log_file.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def save_inspection(
    img_bgr: np.ndarray,
    result: dict[str, Any],
    rack_id: str = "RAK-01",
    side: str = "Upload",
    slot_states: list[str] | None = None,
    slot_labels: list[str] | None = None,
    timestamp: datetime | None = None,
    history_dir: Path | None = None,
) -> dict[str, Any]:
    """Persist an inspection record and its annotated image to history/."""
    hdir = history_dir or get_history_dir()
    img_dir = hdir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    now = timestamp or datetime.now()
    rec_id = f"{now.strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:6]}"
    vis_path = img_dir / f"{rec_id}.jpg"
    vis_bgr = draw_detections(img_bgr, result)
    cv2.imwrite(str(vis_path), vis_bgr)

    total, n_pass, n_fail = summarize_detections(result["detections"])
    record = {
        "id": rec_id,
        "timestamp": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
        "rack_id": rack_id.strip() or "RAK-01",
        "side": side,
        "source_image": Path(result.get("image", "image")).name,
        "annotated_image": str(vis_path),
        "width": result["width"],
        "height": result["height"],
        "total": total,
        "pass_count": n_pass,
        "fail_count": n_fail,
        "slot_states": slot_states,
        "slot_labels": slot_labels,
        "detections": result["detections"],
    }

    records = load_history(hdir)
    records.insert(0, record)
    (hdir / "inspections.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    return record


def clear_history(history_dir: Path | None = None) -> None:
    hdir = history_dir or get_history_dir()
    log_file = hdir / "inspections.json"
    if log_file.exists():
        log_file.unlink()
    img_dir = hdir / "images"
    if img_dir.exists():
        for p in img_dir.iterdir():
            if p.is_file():
                p.unlink()


def seed_history_from_samples(detector: YarnQCDetector, history_dir: Path | None = None) -> int:
    """Run detector on sample/ images and populate initial inspection records."""
    sample_dir = ROOT_DIR / "sample"
    if not sample_dir.exists():
        return 0
    files = sorted(p for p in sample_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS)
    count = 0
    for idx, sp in enumerate(files):
        img = cv2.imread(str(sp))
        if img is None:
            continue
        res = detector.predict_array(img, sp.name)
        slot_states, slot_labels = map_detections_to_rack(res["detections"], res["width"], res["height"])
        rack_num = (idx // 2) + 1
        side = "Sisi Kiri" if idx % 2 == 0 else "Sisi Kanan"
        save_inspection(
            img,
            res,
            rack_id=f"RAK-{rack_num:02d}",
            side=side,
            slot_states=slot_states,
            slot_labels=slot_labels,
            history_dir=history_dir,
        )
        count += 1
    return count
