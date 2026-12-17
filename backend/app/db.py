from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, ForeignKey, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    status: Mapped[str] = mapped_column(default="draft", index=True)
    current_stage: Mapped[str | None]
    progress: Mapped[int] = mapped_column(default=0)
    original_video_path: Mapped[str | None]
    duration_ms: Mapped[int | None]
    video_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None]
    created_at: Mapped[str] = mapped_column(default=now)
    updated_at: Mapped[str] = mapped_column(default=now, onupdate=now)
    job: Mapped[dict] = mapped_column(JSON, default=dict)
    settings_used: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_requests: Mapped[int] = mapped_column(default=0)
    output_dir: Mapped[str | None]


class Scene(Base):
    __tablename__ = "scenes"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    thumbnail_path: Mapped[str]
    video_path: Mapped[str]
    frames: Mapped[list] = mapped_column(JSON)


class SpeechInterval(Base):
    __tablename__ = "speech_intervals"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    start_ms: Mapped[int]
    end_ms: Mapped[int]


class AudioDescription(Base):
    __tablename__ = "descriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"))
    description: Mapped[str]
    source_start_ms: Mapped[int]
    source_end_ms: Mapped[int]
    priority: Mapped[str]
    status: Mapped[str] = mapped_column(default="candidate")
    playback_start_ms: Mapped[int | None]
    playback_end_ms: Mapped[int | None]
    audio_duration_ms: Mapped[int | None]
    audio_path: Mapped[str | None]
    rejection_reason: Mapped[str | None]


class ProcessingStage(Base):
    __tablename__ = "stages"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(default="pending")
    started_at: Mapped[str | None]
    finished_at: Mapped[str | None]
    error_message: Mapped[str | None]


class ProcessingArtifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    type: Mapped[str]
    path: Mapped[str]
    artifact_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[str] = mapped_column(default=now)


def database(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{root / 'projects.sqlite3'}", connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")

    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


def fields(row, *excluded):
    return {
        column.key: getattr(row, column.key)
        for column in row.__table__.columns
        if column.key not in excluded
    }
