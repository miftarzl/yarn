"""Self-checks for UV yarn cone bounding box detection and gradation QC."""

from pathlib import Path
import tempfile

import cv2
import numpy as np

from model import YarnQCDetector, analyze_gradation


def _make_synthetic_cone(graded: bool) -> np.ndarray:
    img = np.full((800, 600, 3), (40, 5, 10), dtype=np.uint8)
    mask = np.zeros((800, 600), dtype=np.uint8)
    cv2.circle(mask, (300, 400), 170, 255, -1)
    cv2.circle(mask, (300, 400), 42, 0, -1)
    yy, xx = np.where(mask > 0)
    img[yy, xx] = (240, 80, 10)  # uniform fluorescent cyan-blue
    if graded:
        # Left half shifts warm/pinkish under UV
        left = xx < 300
        img[yy[left], xx[left]] = (230, 75, 65)
    return img


def test_gradation_synthetic_pass_and_fail() -> None:
    uniform = _make_synthetic_cone(graded=False)
    graded = _make_synthetic_cone(graded=True)
    mask_u = (uniform[:, :, 0] > 120) & (uniform[:, :, 1] > 40)
    mask_g = (graded[:, :, 0] > 120) & (graded[:, :, 1] > 40)

    status_u, score_u, _ = analyze_gradation(uniform, mask_u)
    status_g, score_g, _ = analyze_gradation(graded, mask_g)
    assert status_u == "PASS_QC", f"Expected PASS_QC for uniform cone, got {status_u} ({score_u})"
    assert status_g == "FAIL_QC", f"Expected FAIL_QC for graded cone, got {status_g} ({score_g})"
    assert score_g > score_u


def test_detector_on_synthetic_image() -> None:
    detector = YarnQCDetector(weights="")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "graded.png"
        cv2.imwrite(str(p), _make_synthetic_cone(graded=True))
        res = detector.predict(p)
        assert len(res["detections"]) == 1
        det = res["detections"][0]
        x1, y1, x2, y2 = det["bbox"]
        assert 100 <= x1 < 160 and 200 <= y1 < 260 and 440 < x2 <= 500 and 540 < y2 <= 600
        assert det["qc_status"] == "FAIL_QC"


def test_detector_on_sample_images() -> None:
    samples = sorted(Path("sample").glob("*.jpeg"))
    assert len(samples) == 10
    detector = YarnQCDetector()
    for p in samples:
        res = detector.predict(p)
        assert len(res["detections"]) >= 1, f"No cones detected in {p.name}"
        for d in res["detections"]:
            x1, y1, x2, y2 = d["bbox"]
            assert 0 <= x1 < x2 < res["width"]
            assert 0 <= y1 < y2 < res["height"]
        assert any(d["qc_status"] == "FAIL_QC" for d in res["detections"]), f"Missed FAIL_QC in {p.name}"


def test_default_detector_does_not_import_ultralytics(monkeypatch) -> None:
    import builtins

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "ultralytics" or name.startswith("ultralytics."):
            raise AssertionError("Ultralytics must not be imported during inference")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    sample = sorted(Path("sample").glob("*.jpeg"))[0]
    result = YarnQCDetector().predict(sample)
    assert len(result["detections"]) == 5


def test_predict_array_and_upload_page(tmp_path: Path, monkeypatch) -> None:
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("BENANG_HISTORY_DIR", str(tmp_path / "hist"))
    detector = YarnQCDetector(weights="")
    res = detector.predict_array(_make_synthetic_cone(graded=False), "uniform.png")
    assert len(res["detections"]) == 1 and res["detections"][0]["qc_status"] == "PASS_QC"

    at = AppTest.from_file("pages/1_Inspeksi_Upload.py", default_timeout=20)
    at.run()
    assert not at.exception, f"Upload page raised exception: {at.exception}"
    metric_labels = [m.label for m in at.metric]
    assert metric_labels == ["Total Gulungan", "PASS QC (Seragam)", "FAIL QC (Gradasi)"]
    assert at.metric[0].value == "5"
    assert at.metric[2].value == "5"


def test_home_dashboard_daily_and_history(tmp_path: Path, monkeypatch) -> None:
    from datetime import datetime
    from streamlit.testing.v1 import AppTest
    from app import summarize_daily
    from qc_utils import load_history, save_inspection

    hdir = tmp_path / "hist"
    monkeypatch.setenv("BENANG_HISTORY_DIR", str(hdir))
    detector = YarnQCDetector(weights="")
    uniform = _make_synthetic_cone(graded=False)
    graded = _make_synthetic_cone(graded=True)
    res_u = detector.predict_array(uniform, "u.png")
    res_g = detector.predict_array(graded, "g.png")

    save_inspection(uniform, res_u, rack_id="RAK-01", side="Sisi Kiri", timestamp=datetime(2026, 12, 1, 9, 0))
    save_inspection(graded, res_g, rack_id="RAK-01", side="Sisi Kanan", timestamp=datetime(2026, 12, 1, 9, 5))
    save_inspection(graded, res_g, rack_id="RAK-02", side="Sisi Kiri", timestamp=datetime(2026, 12, 2, 10, 0))

    records = load_history()
    assert len(records) == 3
    daily = summarize_daily(records)
    assert list(daily["Tanggal"]) == ["2026-12-01", "2026-12-02"]
    assert list(daily["Jumlah Rak"]) == [1, 1]
    assert list(daily["PASS QC"]) == [1, 0]
    assert list(daily["FAIL QC"]) == [1, 1]

    at = AppTest.from_file("app.py", default_timeout=20)
    at.run()
    assert not at.exception, f"Home page raised exception: {at.exception}"
    assert [m.label for m in at.metric] == [
        "Jumlah Rak Diperiksa",
        "Total Gulungan Diperiksa",
        "PASS QC (Seragam)",
        "FAIL QC (Gradasi)",
    ]
    assert [m.value for m in at.metric] == ["2", "3", "1", "2"]


def test_rack_preview_page_mapping_and_capture(tmp_path: Path, monkeypatch) -> None:
    from streamlit.testing.v1 import AppTest
    from qc_utils import get_rack_slots, load_history, map_detections_to_rack, render_rack_diagram

    hdir = tmp_path / "hist"
    monkeypatch.setenv("BENANG_HISTORY_DIR", str(hdir))

    assert len(get_rack_slots()) == 37
    sample_dets = [
        {"bbox": [100, 100, 200, 200], "qc_status": "PASS_QC"},
        {"bbox": [900, 1200, 1050, 1400], "qc_status": "FAIL_QC"},
    ]
    states, labels = map_detections_to_rack(sample_dets, 1200, 1600)
    assert states.count("PASS_QC") == 1
    assert states.count("FAIL_QC") == 1
    assert states.count("EMPTY") == 35
    assert len(labels) == 2 and labels[0] != labels[1]
    diagram = render_rack_diagram(states)
    assert diagram.shape == (560, 960, 3)

    at = AppTest.from_file("pages/2_Pratinjau_Rak_2_Kamera.py", default_timeout=20)
    at.run()
    assert not at.exception, f"Preview page raised exception: {at.exception}"
    assert len(at.metric) == 0

    at.button(key="capture_left").click().run()
    assert not at.exception
    assert [m.label for m in at.metric] == ["Total Gulungan", "PASS QC", "FAIL QC", "Kosong (X)"]
    assert at.metric[0].value == "5"
    assert at.metric[3].value == "32"

    at.button(key="capture_right").click().run()
    assert not at.exception
    assert len(at.metric) == 8
    assert at.metric[4].value == "6"
    assert at.metric[7].value == "31"
    # Verify both captures were automatically saved to history
    assert len(load_history()) == 2


def test_fastapi_backend_endpoints(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from backend.main import create_app

    app = create_app(db_url=f"sqlite:///{tmp_path / 'qc.db'}", images_dir=tmp_path / "imgs")
    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["db"] == "connected"

    cfg = client.get("/api/config")
    assert cfg.status_code == 200
    assert cfg.json()["rack_rows"] == [7, 8, 7, 8, 7]
    assert cfg.json()["default_rack_id"] == "RAK-01"

    # Unauthenticated requests must be rejected
    assert client.get("/api/daily").status_code == 401
    assert client.get("/api/users").status_code == 401

    # Login as seeded superadmin
    adm_login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert adm_login.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

    # Superadmin creates an operator account
    cr = client.post(
        "/api/users",
        headers=adm_hdr,
        json={"username": "op1", "full_name": "Operator Satu", "password": "op123", "role": "operator"},
    )
    assert cr.status_code == 200
    op_id = cr.json()["id"]

    # Operator logs in
    op_login = client.post("/api/auth/login", json={"username": "op1", "password": "op123"})
    assert op_login.status_code == 200
    op_hdr = {"Authorization": f"Bearer {op_login.json()['access_token']}"}

    # Operator cannot access monitoring, history, or user management
    assert client.get("/api/daily", headers=op_hdr).status_code == 403
    assert client.get("/api/history", headers=op_hdr).status_code == 403
    assert client.get("/api/users", headers=op_hdr).status_code == 403

    samples = client.get("/api/samples", headers=op_hdr).json()
    assert len(samples) == 10

    # Step 1: Operator scans (preview only -> DB history remains empty)
    scan_res = client.post(
        "/api/inspect-sample",
        headers=op_hdr,
        json={"filename": samples[0], "rack_id": "RAK-01", "side": "Sisi Kiri", "threshold": 0.30},
    )
    assert scan_res.status_code == 200
    preview = scan_res.json()
    assert preview["total"] == 5 and preview["fail_count"] == 5
    assert client.get(f"/api/previews/{preview['preview_image']}").status_code == 200
    assert client.get("/api/history", headers=adm_hdr).json() == []
    assert client.get("/api/next-rack", headers=op_hdr).json()["next_rack_id"] == "RAK-01"

    # Step 2: Operator clicks Save -> committed to DB with inspected_by='op1'
    save_res = client.post("/api/inspections/save", headers=op_hdr, json=preview)
    assert save_res.status_code == 200
    saved = save_res.json()
    assert saved["inspected_by"] == "op1"
    assert client.get(f"/api/images/{saved['annotated_image']}").status_code == 200
    assert client.get("/api/next-rack", headers=op_hdr).json()["next_rack_id"] == "RAK-02"

    daily = client.get("/api/daily", headers=adm_hdr).json()
    assert daily["totals"]["rack_count"] == 1
    assert daily["totals"]["total"] == 5

    # Save a second rack (RAK-02) then delete only RAK-01
    prev2 = dict(preview, rack_id="RAK-02", side="Sisi Kanan")
    assert client.post("/api/inspections/save", headers=op_hdr, json=prev2).status_code == 200
    assert len(client.get("/api/history", headers=adm_hdr).json()) == 2

    # Operator cannot delete rack history; superadmin deletes only RAK-01
    assert client.delete("/api/history/rack/RAK-01", headers=op_hdr).status_code == 403
    del_res = client.delete("/api/history/rack/RAK-01", headers=adm_hdr)
    assert del_res.status_code == 200 and del_res.json()["deleted"] == 1
    remaining = client.get("/api/history", headers=adm_hdr).json()
    assert len(remaining) == 1 and remaining[0]["rack_id"] == "RAK-02"

    # Superadmin resets operator password; operator cannot call reset endpoint
    assert client.patch(f"/api/users/{op_id}/password", headers=op_hdr, json={"new_password": "hack"}).status_code == 403
    assert client.patch(f"/api/users/{op_id}/password", headers=adm_hdr, json={"new_password": "newpass99"}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "op1", "password": "op123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "op1", "password": "newpass99"}).status_code == 200

    # Superadmin deletes operator
    assert client.delete(f"/api/users/{op_id}", headers=adm_hdr).status_code == 200
