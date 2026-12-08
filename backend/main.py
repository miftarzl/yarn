"""FastAPI backend for UV Yarn Cone QC (PostgreSQL + RBAC + Scan-Save Flow)."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
import re
import shutil
import sys
from typing import Any
from uuid import uuid4

import cv2
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import numpy as np
from pydantic import BaseModel
from sqlalchemy import func, select

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.auth import create_token, decode_token, hash_password, verify_password
from backend.db import Inspection, User, check_db_health, create_session_factory, init_db, make_engine
from model import IMAGE_EXTS, YarnQCDetector, draw_detections
from rack_utils import RACK_ROWS, map_detections_to_rack


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str
    full_name: str
    password: str
    role: str = "operator"


class ResetPasswordRequest(BaseModel):
    new_password: str


class SampleInspectRequest(BaseModel):
    filename: str
    rack_id: str = "RAK-01"
    side: str = "Sisi Kiri"
    threshold: float = 0.30


class SaveInspectionRequest(BaseModel):
    preview_image: str
    rack_id: str = "RAK-01"
    side: str = "Sisi Kiri"
    source_image: str
    width: int
    height: int
    total: int
    pass_count: int
    fail_count: int
    slot_states: list[str] | None = None
    slot_labels: list[str] | None = None
    detections: list[dict[str, Any]] = []


@lru_cache(maxsize=8)
def get_detector(threshold: float) -> YarnQCDetector:
    return YarnQCDetector(gradation_threshold=round(threshold, 2))


def create_app(db_url: str | None = None, images_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="UV Yarn QC Industrial API", version="2.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    engine = make_engine(db_url)
    SessionLocal = create_session_factory(engine)
    img_root = images_dir or (ROOT_DIR / "history" / "images")
    preview_root = img_root.parent / "previews"
    img_root.mkdir(parents=True, exist_ok=True)
    preview_root.mkdir(parents=True, exist_ok=True)
    sample_root = ROOT_DIR / "sample"

    try:
        init_db(engine)
    except Exception:
        pass

    def get_current_user(authorization: str | None = Header(default=None)) -> User:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Login diperlukan")
        payload = decode_token(authorization.split(" ", 1)[1].strip())
        if not payload:
            raise HTTPException(status_code=401, detail="Sesi tidak valid atau kadaluarsa")
        with SessionLocal() as db:
            user = db.get(User, int(payload["uid"]))
            if user is None or not user.is_active:
                raise HTTPException(status_code=401, detail="Akun tidak aktif")
            return user

    def require_superadmin(user: User = Depends(get_current_user)) -> User:
        if user.role != "superadmin":
            raise HTTPException(status_code=403, detail="Akses khusus Superadmin")
        return user

    def _run_preview(
        img_bgr: np.ndarray,
        filename: str,
        rack_id: str,
        side: str,
        threshold: float,
    ) -> dict[str, Any]:
        detector = get_detector(round(float(threshold), 2))
        res = detector.predict_array(img_bgr, filename)
        slot_states, slot_labels = map_detections_to_rack(res["detections"], res["width"], res["height"])

        preview_name = f"prev-{uuid4().hex[:10]}.jpg"
        cv2.imwrite(str(preview_root / preview_name), draw_detections(img_bgr, res))

        total = len(res["detections"])
        n_pass = sum(1 for d in res["detections"] if d["qc_status"] == "PASS_QC")
        return {
            "preview_image": preview_name,
            "rack_id": (rack_id or "RAK-01").strip(),
            "side": side,
            "source_image": Path(filename).name,
            "width": res["width"],
            "height": res["height"],
            "total": total,
            "pass_count": n_pass,
            "fail_count": total - n_pass,
            "slot_states": slot_states,
            "slot_labels": slot_labels,
            "detections": res["detections"],
        }

    def _commit_inspection(req: SaveInspectionRequest, username: str) -> dict[str, Any]:
        now = datetime.now()
        rec_id = f"{now.strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:6]}"
        img_name = f"{rec_id}.jpg"
        src_preview = (preview_root / req.preview_image).resolve()
        if not src_preview.is_file() or src_preview.parent != preview_root.resolve():
            raise HTTPException(status_code=404, detail="Gambar hasil scan tidak ditemukan")
        shutil.copy2(src_preview, img_root / img_name)

        row = Inspection(
            id=rec_id,
            created_at=now,
            inspect_date=now.strftime("%Y-%m-%d"),
            rack_id=(req.rack_id or "RAK-01").strip(),
            side=req.side,
            inspected_by=username,
            source_image=Path(req.source_image).name,
            annotated_image=img_name,
            width=req.width,
            height=req.height,
            total=req.total,
            pass_count=req.pass_count,
            fail_count=req.fail_count,
            slot_states=req.slot_states,
            slot_labels=req.slot_labels,
            detections=req.detections,
        )
        with SessionLocal() as db:
            db.add(row)
            db.commit()
            db.refresh(row)
            return row.to_dict()

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        ok, detail = check_db_health(engine)
        if ok:
            init_db(engine)
        return {"status": "ok" if ok else "degraded", "db": "connected" if ok else "error", "detail": detail}

    @app.get("/api/config")
    def get_config() -> dict[str, Any]:
        import os

        prefix = os.environ.get("RACK_PREFIX", "RAK")
        return {
            "default_threshold": float(os.environ.get("DEFAULT_GRADATION_THRESHOLD", "0.30")),
            "min_threshold": 0.10,
            "max_threshold": 0.80,
            "threshold_step": 0.02,
            "rack_rows": list(RACK_ROWS),
            "rack_total_slots": sum(RACK_ROWS),
            "default_rack_id": f"{prefix}-01",
            "roles": [
                {"value": "operator", "label": "Operator (Hanya Scan)"},
                {"value": "superadmin", "label": "Superadmin (Akses Penuh)"},
            ],
        }

    def _user_payload(u: User) -> dict[str, Any]:
        data = u.to_dict()
        data["allowed_tabs"] = (
            ["monitoring", "camera", "upload", "users"] if u.role == "superadmin" else ["camera", "upload"]
        )
        return data

    @app.post("/api/auth/login")
    def login(req: LoginRequest) -> dict[str, Any]:
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.username == req.username.strip()))
            if user is None or not verify_password(req.password, user.password_hash):
                raise HTTPException(status_code=401, detail="Username atau password salah")
            if not user.is_active:
                raise HTTPException(status_code=403, detail="Akun dinonaktifkan oleh Superadmin")
            token = create_token(user.id, user.username, user.role)
            return {"access_token": token, "user": _user_payload(user)}

    @app.get("/api/auth/me")
    def auth_me(user: User = Depends(get_current_user)) -> dict[str, Any]:
        return _user_payload(user)

    @app.get("/api/users")
    def list_users(_: User = Depends(require_superadmin)) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            users = db.scalars(select(User).order_by(User.id.asc())).all()
            return [u.to_dict() for u in users]

    @app.post("/api/users")
    def create_user(req: CreateUserRequest, _: User = Depends(require_superadmin)) -> dict[str, Any]:
        uname = req.username.strip()
        if not uname or len(req.password) < 4:
            raise HTTPException(status_code=400, detail="Username wajib diisi & password minimal 4 karakter")
        if req.role not in ("operator", "superadmin"):
            raise HTTPException(status_code=400, detail="Role harus operator atau superadmin")
        with SessionLocal() as db:
            if db.scalar(select(User).where(User.username == uname)) is not None:
                raise HTTPException(status_code=409, detail=f"Username '{uname}' sudah terdaftar")
            u = User(
                username=uname,
                full_name=(req.full_name or uname).strip(),
                password_hash=hash_password(req.password),
                role=req.role,
                is_active=True,
            )
            db.add(u)
            db.commit()
            db.refresh(u)
            return u.to_dict()

    @app.patch("/api/users/{user_id}/toggle")
    def toggle_user(user_id: int, current: User = Depends(require_superadmin)) -> dict[str, Any]:
        if user_id == current.id:
            raise HTTPException(status_code=400, detail="Tidak bisa menonaktifkan akun sendiri")
        with SessionLocal() as db:
            u = db.get(User, user_id)
            if u is None:
                raise HTTPException(status_code=404, detail="User tidak ditemukan")
            u.is_active = not u.is_active
            db.commit()
            db.refresh(u)
            return u.to_dict()

    @app.patch("/api/users/{user_id}/password")
    def reset_user_password(
        user_id: int,
        req: ResetPasswordRequest,
        _: User = Depends(require_superadmin),
    ) -> dict[str, str]:
        if len(req.new_password) < 4:
            raise HTTPException(status_code=400, detail="Password baru minimal 4 karakter")
        with SessionLocal() as db:
            u = db.get(User, user_id)
            if u is None:
                raise HTTPException(status_code=404, detail="User tidak ditemukan")
            u.password_hash = hash_password(req.new_password)
            db.commit()
            return {"status": "password_updated", "username": u.username}

    @app.delete("/api/users/{user_id}")
    def delete_user(user_id: int, current: User = Depends(require_superadmin)) -> dict[str, str]:
        if user_id == current.id:
            raise HTTPException(status_code=400, detail="Tidak bisa menghapus akun sendiri")
        with SessionLocal() as db:
            u = db.get(User, user_id)
            if u is None:
                raise HTTPException(status_code=404, detail="User tidak ditemukan")
            db.delete(u)
            db.commit()
        return {"status": "deleted"}

    @app.get("/api/samples")
    def list_samples(_: User = Depends(get_current_user)) -> list[str]:
        if not sample_root.exists():
            return []
        return sorted(p.name for p in sample_root.iterdir() if p.suffix.lower() in IMAGE_EXTS)

    @app.get("/api/next-rack")
    def next_rack(_: User = Depends(get_current_user)) -> dict[str, str]:
        with SessionLocal() as db:
            rack_ids = db.scalars(select(Inspection.rack_id).distinct()).all()
        max_num = 0
        for rid in rack_ids:
            m = re.match(r"^RAK-(\d+)$", (rid or "").strip(), re.IGNORECASE)
            if m:
                max_num = max(max_num, int(m.group(1)))
        return {"next_rack_id": f"RAK-{max_num + 1:02d}"}

    @app.get("/api/samples/{filename}")
    def get_sample_image(filename: str):
        target = (sample_root / filename).resolve()
        if not target.is_file() or target.parent != sample_root.resolve():
            raise HTTPException(status_code=404, detail="Sample image not found")
        return FileResponse(target)

    @app.get("/api/previews/{filename}")
    def get_preview_image(filename: str):
        target = (preview_root / filename).resolve()
        if not target.is_file() or target.parent != preview_root.resolve():
            raise HTTPException(status_code=404, detail="Preview image not found")
        return FileResponse(target)

    @app.get("/api/images/{filename}")
    def get_annotated_image(filename: str):
        target = (img_root / filename).resolve()
        if not target.is_file() or target.parent != img_root.resolve():
            raise HTTPException(status_code=404, detail="Annotated image not found")
        return FileResponse(target)

    @app.post("/api/inspect")
    async def inspect_upload(
        file: UploadFile = File(...),
        rack_id: str = Form("RAK-01"),
        side: str = Form("Upload"),
        threshold: float = Form(0.30),
        _: User = Depends(get_current_user),
    ) -> dict[str, Any]:
        raw = await file.read()
        arr = np.frombuffer(raw, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise HTTPException(status_code=400, detail="Invalid image file")
        return _run_preview(img, file.filename or "upload.jpg", rack_id, side, threshold)

    @app.post("/api/inspect-sample")
    def inspect_sample(req: SampleInspectRequest, _: User = Depends(get_current_user)) -> dict[str, Any]:
        target = (sample_root / req.filename).resolve()
        if not target.is_file() or target.parent != sample_root.resolve():
            raise HTTPException(status_code=404, detail="Sample file not found")
        img = cv2.imread(str(target))
        if img is None:
            raise HTTPException(status_code=400, detail="Failed to decode sample image")
        return _run_preview(img, target.name, req.rack_id, req.side, req.threshold)

    @app.post("/api/inspections/save")
    def save_inspection_endpoint(
        req: SaveInspectionRequest,
        user: User = Depends(get_current_user),
    ) -> dict[str, Any]:
        return _commit_inspection(req, user.username)

    @app.get("/api/daily")
    def daily_summary(_: User = Depends(require_superadmin)) -> dict[str, Any]:
        with SessionLocal() as db:
            rows = db.execute(
                select(
                    Inspection.inspect_date,
                    func.count(func.distinct(Inspection.rack_id)).label("rack_count"),
                    func.sum(Inspection.total).label("total"),
                    func.sum(Inspection.pass_count).label("pass_count"),
                    func.sum(Inspection.fail_count).label("fail_count"),
                )
                .group_by(Inspection.inspect_date)
                .order_by(Inspection.inspect_date.asc())
            ).all()

        daily = [
            {
                "date": r.inspect_date,
                "rack_count": int(r.rack_count or 0),
                "total": int(r.total or 0),
                "pass_count": int(r.pass_count or 0),
                "fail_count": int(r.fail_count or 0),
            }
            for r in rows
        ]
        totals = {
            "rack_count": sum(d["rack_count"] for d in daily),
            "total": sum(d["total"] for d in daily),
            "pass_count": sum(d["pass_count"] for d in daily),
            "fail_count": sum(d["fail_count"] for d in daily),
        }
        return {"totals": totals, "daily": daily}

    @app.get("/api/history")
    def get_history(date: str | None = None, limit: int = 100, _: User = Depends(require_superadmin)) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            stmt = select(Inspection).order_by(Inspection.created_at.desc()).limit(limit)
            if date:
                stmt = stmt.where(Inspection.inspect_date == date)
            rows = db.scalars(stmt).all()
            return [r.to_dict() for r in rows]

    @app.post("/api/seed-samples")
    def seed_samples(threshold: float = 0.30, user: User = Depends(require_superadmin)) -> dict[str, int]:
        if not sample_root.exists():
            return {"added": 0}
        files = sorted(p for p in sample_root.iterdir() if p.suffix.lower() in IMAGE_EXTS)
        added = 0
        for idx, p in enumerate(files):
            img = cv2.imread(str(p))
            if img is None:
                continue
            rack_num = (idx // 2) + 1
            side = "Sisi Kiri" if idx % 2 == 0 else "Sisi Kanan"
            prev = _run_preview(img, p.name, f"RAK-{rack_num:02d}", side, threshold)
            _commit_inspection(SaveInspectionRequest(**prev), user.username)
            added += 1
        return {"added": added}

    @app.delete("/api/history/rack/{rack_id}")
    def delete_rack_history(rack_id: str, _: User = Depends(require_superadmin)) -> dict[str, Any]:
        with SessionLocal() as db:
            rows = db.scalars(select(Inspection).where(Inspection.rack_id == rack_id)).all()
            if not rows:
                raise HTTPException(status_code=404, detail=f"Riwayat rak '{rack_id}' tidak ditemukan")
            img_names = [r.annotated_image for r in rows]
            for r in rows:
                db.delete(r)
            db.commit()
        for name in img_names:
            p = (img_root / name).resolve()
            if p.is_file() and p.parent == img_root.resolve():
                p.unlink()
        return {"status": "deleted", "rack_id": rack_id, "deleted": len(img_names)}

    return app


app = create_app()
