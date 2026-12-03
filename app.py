"""Main Dashboard: Daily UV Yarn QC Summary, Charts, and Inspection History."""

from __future__ import annotations

from pathlib import Path

import cv2
import pandas as pd
import streamlit as st

from qc_utils import (
    build_detection_rows,
    clear_history,
    load_detector,
    load_history,
    render_rack_diagram,
    seed_history_from_samples,
)


def summarize_daily(records: list[dict]) -> pd.DataFrame:
    """Aggregate rack count, total cones, PASS, and FAIL per calendar date."""
    if not records:
        return pd.DataFrame(columns=["Tanggal", "Jumlah Rak", "Total Gulungan", "PASS QC", "FAIL QC"])
    df = pd.DataFrame(records)
    daily = (
        df.groupby("date", as_index=False)
        .agg(
            racks=("rack_id", "nunique"),
            total=("total", "sum"),
            passed=("pass_count", "sum"),
            failed=("fail_count", "sum"),
        )
        .rename(
            columns={
                "date": "Tanggal",
                "racks": "Jumlah Rak",
                "total": "Total Gulungan",
                "passed": "PASS QC",
                "failed": "FAIL QC",
            }
        )
        .sort_values("Tanggal")
    )
    return daily


def main() -> None:
    st.set_page_config(page_title="Dashboard QC Benang UV", layout="wide")
    st.title("Dashboard Monitoring QC Benang Sinar UV")
    st.caption("Ringkasan jumlah rak dan gulungan benang yang diperiksa per hari, grafik PASS/FAIL, serta riwayat tiap pemeriksaan.")

    with st.sidebar:
        st.header("Kelola Riwayat")
        if st.button("Isi Contoh Riwayat dari sample/", use_container_width=True):
            detector = load_detector(None, 0.30)
            added = seed_history_from_samples(detector)
            st.success(f"{added} pemeriksaan dari sample/ ditambahkan.")
            st.rerun()
        if st.button("Hapus Semua Riwayat", use_container_width=True):
            clear_history()
            st.rerun()

    records = load_history()
    if not records:
        st.info(
            "Belum ada riwayat pemeriksaan. Jalankan pemeriksaan di halaman **Inspeksi Upload** atau **Pratinjau Rak 2 Kamera**, "
            "atau klik tombol di bawah untuk memuat data contoh dari folder `sample/`."
        )
        if st.button("Muat Data Contoh dari sample/ (10 Pemeriksaan)", type="primary"):
            detector = load_detector(None, 0.30)
            seed_history_from_samples(detector)
            st.rerun()
        return

    all_dates = sorted({r["date"] for r in records}, reverse=True)
    selected_dates = st.multiselect("Filter Tanggal", options=all_dates, default=all_dates)
    filtered = [r for r in records if r["date"] in selected_dates] if selected_dates else records

    daily_df = summarize_daily(filtered)
    total_racks = int(daily_df["Jumlah Rak"].sum())
    total_cones = int(daily_df["Total Gulungan"].sum())
    total_pass = int(daily_df["PASS QC"].sum())
    total_fail = int(daily_df["FAIL QC"].sum())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Jumlah Rak Diperiksa", total_racks)
    c2.metric("Total Gulungan Diperiksa", total_cones)
    c3.metric("PASS QC (Seragam)", total_pass)
    c4.metric("FAIL QC (Gradasi)", total_fail)

    st.subheader("Grafik Pemeriksaan Harian")
    g1, g2 = st.columns(2)
    with g1:
        st.markdown("**Jumlah Gulungan PASS vs FAIL per Hari**")
        st.bar_chart(
            daily_df,
            x="Tanggal",
            y=["PASS QC", "FAIL QC"],
            color=["#16a34a", "#dc2626"],
            stack=True,
        )
    with g2:
        st.markdown("**Jumlah Rak Diperiksa per Hari**")
        st.bar_chart(daily_df, x="Tanggal", y="Jumlah Rak", color="#2563eb")

    st.markdown("**Rekap Harian**")
    st.dataframe(daily_df, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Riwayat Tiap Pemeriksaan")
    hist_rows = [
        {
            "ID": r["id"],
            "Waktu": r["timestamp"].replace("T", " "),
            "Kode Rak": r["rack_id"],
            "Sisi / Sumber": r["side"],
            "File": r["source_image"],
            "Total Gulungan": r["total"],
            "PASS": r["pass_count"],
            "FAIL": r["fail_count"],
        }
        for r in filtered
    ]
    st.dataframe(hist_rows, use_container_width=True, hide_index=True)

    st.subheader("Detail Hasil Pemeriksaan")
    picked = st.selectbox(
        "Pilih pemeriksaan untuk melihat hasil deteksi dan posisi rak",
        options=filtered,
        format_func=lambda r: (
            f"{r['timestamp'].replace('T', ' ')} | {r['rack_id']} ({r['side']}) — "
            f"{r['source_image']} [Total: {r['total']}, PASS: {r['pass_count']}, FAIL: {r['fail_count']}]"
        ),
    )
    if picked:
        vis_path = Path(picked["annotated_image"])
        has_rack = bool(picked.get("slot_states"))
        if has_rack:
            col_img, col_rack = st.columns(2)
            with col_img:
                if vis_path.exists():
                    img = cv2.imread(str(vis_path))
                    st.image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), caption="Hasil Bounding Box", use_container_width=True)
            with col_rack:
                st.image(
                    render_rack_diagram(picked["slot_states"]),
                    caption="Posisi Rak (Hijau = PASS | Merah = FAIL | X = Kosong)",
                    use_container_width=True,
                )
        elif vis_path.exists():
            img = cv2.imread(str(vis_path))
            st.image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), caption="Hasil Bounding Box", use_container_width=True)

        if picked["detections"]:
            st.dataframe(
                build_detection_rows(picked["detections"], slot_labels=picked.get("slot_labels")),
                use_container_width=True,
                hide_index=True,
            )


if __name__ == "__main__":
    main()
