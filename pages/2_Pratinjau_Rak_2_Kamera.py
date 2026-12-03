"""Temporary 2-camera side-by-side rack preview page for UV yarn QC."""

from __future__ import annotations

from pathlib import Path
import sys

import cv2
import numpy as np
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from model import IMAGE_EXTS, draw_detections
from qc_utils import (
    build_detection_rows,
    decode_uploaded_image,
    get_rack_slots,
    load_detector,
    map_detections_to_rack,
    render_rack_diagram,
    save_inspection,
    summarize_detections,
)


def _frame_camera_view(img_bgr: np.ndarray, width: int = 800, height: int = 480) -> np.ndarray:
    """Fit any portrait/landscape image into a fixed 5:3 camera display frame (RGB)."""
    ih, iw = img_bgr.shape[:2]
    scale = min(width / iw, height / ih)
    nw, nh = max(1, int(round(iw * scale))), max(1, int(round(ih * scale)))
    resized = cv2.resize(img_bgr, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.full((height, width, 3), 18, dtype=np.uint8)
    x0, y0 = (width - nw) // 2, (height - nh) // 2
    canvas[y0 : y0 + nh, x0 : x0 + nw] = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    return canvas


def _get_camera_feed(side_key: str, sample_files: list[Path], default_idx: int) -> tuple[str, np.ndarray] | None:
    mode = st.radio(
        "Sumber Kamera",
        ["Simulasi Kamera (Upload / Sampel)", "Webcam Langsung"],
        horizontal=True,
        key=f"mode_{side_key}",
    )
    if mode == "Webcam Langsung":
        cam_file = st.camera_input("Feed Kamera", key=f"webcam_{side_key}")
        if cam_file is None:
            return None
        img = decode_uploaded_image(cam_file.getvalue())
        return (cam_file.name, img) if img is not None else None

    uploaded = st.file_uploader(
        "Upload gambar kamera (opsional)",
        type=["jpg", "jpeg", "png", "bmp", "webp"],
        key=f"upload_{side_key}",
    )
    if uploaded is not None:
        img = decode_uploaded_image(uploaded.getvalue())
        return (uploaded.name, img) if img is not None else None

    if sample_files:
        safe_idx = min(default_idx, len(sample_files) - 1)
        picked = st.selectbox(
            "Pilih feed contoh dari sample/",
            options=sample_files,
            index=safe_idx,
            format_func=lambda p: p.name,
            key=f"sample_{side_key}",
        )
        img = cv2.imread(str(picked))
        return (picked.name, img) if img is not None else None
    return None


def _render_camera_panel(
    title: str,
    side_label: str,
    side_key: str,
    rack_id: str,
    detector,
    sample_files: list[Path],
    default_idx: int,
) -> None:
    st.subheader(title)
    state_key = f"captured_{side_key}"
    feed = _get_camera_feed(side_key, sample_files, default_idx)

    captured = st.session_state.get(state_key)
    if captured is not None:
        img_name, img_bgr, result = captured
        vis_bgr = draw_detections(img_bgr, result)
        st.image(
            _frame_camera_view(vis_bgr),
            caption=f"Hasil Capture {title}: {img_name}",
            use_container_width=True,
        )
    elif feed is not None:
        feed_name, feed_bgr = feed
        st.image(
            _frame_camera_view(feed_bgr),
            caption=f"Pratinjau {title}: {feed_name} (Klik 'Ambil Gambar' di bawah)",
            use_container_width=True,
        )
    else:
        st.info("Belum ada gambar/feed kamera. Pilih gambar atau aktifkan webcam.")

    btn_col1, btn_col2 = st.columns([3, 1])
    with btn_col1:
        capture_clicked = st.button(
            "Ambil Gambar",
            type="primary",
            use_container_width=True,
            key=f"capture_{side_key}",
            disabled=(feed is None),
        )
    with btn_col2:
        reset_clicked = st.button(
            "Reset",
            use_container_width=True,
            key=f"reset_{side_key}",
            disabled=(state_key not in st.session_state),
        )

    if reset_clicked:
        st.session_state.pop(state_key, None)
        st.rerun()

    if capture_clicked and feed is not None:
        img_name, img_bgr = feed
        result = detector.predict_array(img_bgr, img_name)
        slot_states, slot_labels = map_detections_to_rack(result["detections"], result["width"], result["height"])
        save_inspection(
            img_bgr,
            result,
            rack_id=rack_id,
            side=side_label,
            slot_states=slot_states,
            slot_labels=slot_labels,
        )
        st.session_state[state_key] = (img_name, img_bgr, result)
        st.rerun()

    captured = st.session_state.get(state_key)
    if captured is None:
        slot_states = ["EMPTY"] * len(get_rack_slots())
        st.markdown("**Gambaran Posisi Rak**")
        st.image(
            render_rack_diagram(slot_states),
            caption="Hijau = PASS | Merah = FAIL | X = Kosong (Belum diambil gambar)",
            use_container_width=True,
        )
        st.caption("Klik **Ambil Gambar** untuk menampilkan hasil deteksi, perhitungan, dan tabel.")
        return

    _, _, result = captured
    slot_states, slot_labels = map_detections_to_rack(result["detections"], result["width"], result["height"])
    st.markdown("**Gambaran Posisi Rak**")
    st.image(
        render_rack_diagram(slot_states),
        caption="Hijau = PASS | Merah = FAIL | X = Kosong (tidak ada gulungan benang)",
        use_container_width=True,
    )

    total, n_pass, n_fail = summarize_detections(result["detections"])
    n_empty = slot_states.count("EMPTY")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Gulungan", total)
    m2.metric("PASS QC", n_pass)
    m3.metric("FAIL QC", n_fail)
    m4.metric("Kosong (X)", n_empty)

    if result["detections"]:
        st.dataframe(
            build_detection_rows(result["detections"], slot_labels=slot_labels),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.warning("Tidak ada gulungan benang terdeteksi pada gambar yang diambil.")


def main() -> None:
    st.set_page_config(page_title="Pratinjau Rak 2 Kamera", layout="wide")
    st.title("Pratinjau Rak 2 Kamera (Sisi Kiri & Sisi Kanan)")
    st.caption(
        "Pratinjau sementara untuk 2 kamera bersebelahan dengan pemetaan status gulungan pada rak (37 posisi per sisi). "
        "Setiap pengambilan gambar otomatis tersimpan ke Riwayat di halaman utama."
    )

    with st.sidebar:
        st.header("Pengaturan Model")
        rack_id = st.text_input("Kode Rak", value="RAK-01")
        threshold = st.slider("Threshold Gradasi FAIL_QC", min_value=0.10, max_value=0.80, value=0.30, step=0.02)
        weights_input = st.text_input(
            "Path Bobot YOLO (.pt, opsional)",
            value="",
            help="Kosongkan untuk otomatis memakai weights/best.pt hasil training.",
        )

    try:
        detector = load_detector(weights_input, threshold)
    except Exception as exc:
        st.error(f"Gagal memuat model: {exc}")
        return

    sample_dir = ROOT_DIR / "sample"
    sample_files = sorted(p for p in sample_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS) if sample_dir.exists() else []

    col_left, col_right = st.columns(2, gap="large")
    with col_left:
        _render_camera_panel("Kamera 1 (Sisi Kiri)", "Sisi Kiri", "left", rack_id, detector, sample_files, default_idx=0)
    with col_right:
        _render_camera_panel("Kamera 2 (Sisi Kanan)", "Sisi Kanan", "right", rack_id, detector, sample_files, default_idx=1)


if __name__ == "__main__":
    main()
