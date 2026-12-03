"""Upload & Batch UV Yarn Cone Inspection Page."""

from __future__ import annotations

import json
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
    load_detector,
    save_inspection,
    summarize_detections,
)


def main() -> None:
    st.set_page_config(page_title="Inspeksi Upload - QC Benang UV", layout="wide")
    st.title("Inspeksi Upload Gambar Gulungan Benang UV")
    st.caption("Upload gambar gulungan benang UV untuk mendeteksi bounding box serta menghitung PASS dan FAIL QC.")

    with st.sidebar:
        st.header("Pengaturan Model")
        rack_id = st.text_input("Kode Rak", value="RAK-01")
        threshold = st.slider("Threshold Gradasi FAIL_QC", min_value=0.10, max_value=0.80, value=0.30, step=0.02)
        weights_input = st.text_input(
            "Path Bobot YOLO (.pt, opsional)",
            value="",
            help="Kosongkan untuk otomatis memakai weights/best.pt hasil training.",
        )

    uploaded_files = st.file_uploader(
        "Upload gambar gulungan benang (JPG/PNG)",
        type=["jpg", "jpeg", "png", "bmp", "webp"],
        accept_multiple_files=True,
    )

    sample_dir = ROOT_DIR / "sample"
    sample_files = sorted(p for p in sample_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS) if sample_dir.exists() else []
    selected_samples: list[Path] = []
    if not uploaded_files and sample_files:
        selected_samples = st.multiselect(
            "Atau pilih gambar contoh dari folder sample/",
            options=sample_files,
            default=[sample_files[0]],
            format_func=lambda p: p.name,
        )

    images_to_run: list[tuple[str, np.ndarray, bool]] = []
    for uf in uploaded_files or []:
        img = decode_uploaded_image(uf.getvalue())
        if img is not None:
            images_to_run.append((uf.name, img, True))
    for sp in selected_samples:
        img = cv2.imread(str(sp))
        if img is not None:
            images_to_run.append((sp.name, img, False))

    if not images_to_run:
        st.info("Silakan upload satu atau beberapa gambar untuk memulai deteksi.")
        return

    try:
        detector = load_detector(weights_input, threshold)
    except Exception as exc:
        st.error(f"Gagal memuat model: {exc}")
        return

    results = [detector.predict_array(img, name) for name, img, _ in images_to_run]

    # Auto-save newly uploaded inspections into persistent history once per upload batch
    saved_keys: set[str] = st.session_state.setdefault("saved_upload_keys", set())
    for (name, img, is_upload), res in zip(images_to_run, results):
        if is_upload:
            sig = f"{rack_id}:{name}:{res['width']}x{res['height']}:{len(res['detections'])}"
            if sig not in saved_keys:
                save_inspection(img, res, rack_id=rack_id, side="Upload")
                saved_keys.add(sig)

    if st.button("Simpan Hasil Ini ke Riwayat", disabled=not images_to_run):
        for (_, img, _), res in zip(images_to_run, results):
            save_inspection(img, res, rack_id=rack_id, side="Upload")
        st.success("Hasil pemeriksaan disimpan ke riwayat.")

    grand_total = sum(len(r["detections"]) for r in results)
    grand_pass = sum(summarize_detections(r["detections"])[1] for r in results)
    grand_fail = grand_total - grand_pass

    st.subheader("Ringkasan Hasil QC")
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Gulungan", grand_total)
    c2.metric("PASS QC (Seragam)", grand_pass)
    c3.metric("FAIL QC (Gradasi)", grand_fail)

    for (name, img, _), res in zip(images_to_run, results):
        st.divider()
        total, n_pass, n_fail = summarize_detections(res["detections"])
        st.markdown(f"### {name} — Total: **{total}** | PASS: **{n_pass}** | FAIL: **{n_fail}**")

        col_orig, col_det = st.columns(2)
        with col_orig:
            st.image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), caption="Gambar Input", use_container_width=True)
        with col_det:
            vis = draw_detections(img, res)
            st.image(cv2.cvtColor(vis, cv2.COLOR_BGR2RGB), caption="Hasil Deteksi Bounding Box", use_container_width=True)

        if res["detections"]:
            st.dataframe(build_detection_rows(res["detections"]), use_container_width=True, hide_index=True)
        else:
            st.warning("Tidak ada gulungan benang yang terdeteksi pada gambar ini.")

    st.download_button(
        label="Download Hasil QC (JSON)",
        data=json.dumps(results, indent=2),
        file_name="qc_results.json",
        mime="application/json",
    )


if __name__ == "__main__":
    main()
