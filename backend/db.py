"""PostgreSQL / SQLAlchemy database layer for UV Yarn QC inspections."""

from __future__ import annotations

from datetime import datetime
import os
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import JSON, Boolean, DateTime, Integer, String, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from backend.auth import hash_password

load_dotenv()

DEFAULT_PG_URL = "postgresql+psycopg2://postgres:postgres@localhost:5433/benang_qc"


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_PG_URL)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="operator")  # "superadmin" | "operator"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "username": self.username,
            "full_name": self.full_name,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(timespec="seconds"),
        }


class Inspection(Base):
    __tablename__ = "inspections"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, default=datetime.now)
    inspect_date: Mapped[str] = mapped_column(String(10), index=True)
    rack_id: Mapped[str] = mapped_column(String(64), index=True)
    side: Mapped[str] = mapped_column(String(32))
    inspected_by: Mapped[str] = mapped_column(String(64), default="admin")
    source_image: Mapped[str] = mapped_column(String(255))
    annotated_image: Mapped[str] = mapped_column(String(255))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    pass_count: Mapped[int] = mapped_column(Integer)
    fail_count: Mapped[int] = mapped_column(Integer)
    slot_states: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    slot_labels: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    detections: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.created_at.isoformat(timespec="seconds"),
            "date": self.inspect_date,
            "rack_id": self.rack_id,
            "side": self.side,
            "inspected_by": self.inspected_by,
            "source_image": self.source_image,
            "annotated_image": self.annotated_image,
            "width": self.width,
            "height": self.height,
            "total": self.total,
            "pass_count": self.pass_count,
            "fail_count": self.fail_count,
            "slot_states": self.slot_states,
            "slot_labels": self.slot_labels,
            "detections": self.detections,
        }


def make_engine(db_url: str | None = None):
    url = db_url or get_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {"connect_timeout": 3}
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


def init_db(engine) -> None:
    Base.metadata.create_all(bind=engine)
    # Ensure inspected_by exists on pre-existing inspections tables
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE inspections ADD COLUMN IF NOT EXISTS inspected_by VARCHAR(64) DEFAULT 'admin'"))
        else:
            cols = [r[1] for r in conn.execute(text("PRAGMA table_info(inspections)")).fetchall()]
            if "inspected_by" not in cols:
                conn.execute(text("ALTER TABLE inspections ADD COLUMN inspected_by VARCHAR(64) DEFAULT 'admin'"))

    # Seed default superadmin if no superadmin exists
    with Session(engine) as db:
        existing = db.scalar(select(User).where(User.role == "superadmin"))
        if existing is None:
            default_pw = os.environ.get("SUPERADMIN_PASSWORD", "admin123")
            db.add(
                User(
                    username="admin",
                    full_name="Superadmin QC",
                    password_hash=hash_password(default_pw),
                    role="superadmin",
                    is_active=True,
                )
            )
            db.commit()


def check_db_health(engine) -> tuple[bool, str]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:
        return False, str(exc)


def create_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)
