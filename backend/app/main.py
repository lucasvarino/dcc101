import json
import shutil
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select, update

from .config import Settings
from .db import AudioDescription, ProcessingArtifact, ProcessingStage, Project, Scene, SpeechInterval, database, fields
from .jobs import ACTIVE, PACKAGE_STAGES, REVISION_STAGES, STAGES, new_job, project_rows, serialize_descriptions
from .pipeline.dash import NS
from .pipeline.media import MediaError, validate
from .pipeline.scheduling import overlap
from .schemas import DescriptionEdit, ProjectCreate


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    sessions = database(settings.storage_dir)
    upload_limit = settings.max_upload_mb * 1_000_000

    @asynccontextmanager
    async def lifespan(_app):
        # The local deployment runs one API process for a given storage directory.
        with sessions.begin() as db:
            for project in db.scalars(select(Project).where(Project.status == "uploading")):
                root = settings.storage_dir / project.id
                source = root / "original.mp4"
                (root / "upload.tmp.mp4").unlink(missing_ok=True)
                if source.is_file():
                    try:
                        metadata = validate(source, settings.max_duration_ms)
                    except MediaError:
                        project.status = "draft"
                    else:
                        project.status = "uploaded"
                        project.original_video_path = source.name
                        project.duration_ms = metadata["duration_ms"]
                        project.video_metadata = metadata
                else:
                    project.status = "draft"
        yield

    app = FastAPI(title="AudioCena", version="1.0.0", lifespan=lifespan)

    @app.middleware("http")
    async def reject_oversize_upload(request: Request, call_next):
        if request.method == "POST" and request.url.path.endswith("/upload"):
            declared = request.headers.get("content-length", "")
            if declared.isdecimal() and int(declared) > upload_limit + 65_536:
                return JSONResponse({"detail": f"O arquivo excede {settings.max_upload_mb} MB."}, status_code=413)
        return await call_next(request)
    app.add_middleware(
        CORSMiddleware, allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
        allow_methods=["*"], allow_headers=["*"],
        expose_headers=["Content-Length", "Content-Range", "Accept-Ranges"],
    )

    def session():
        with sessions() as db:
            yield db

    def get_project(project_id, db):
        item = db.get(Project, project_id)
        if item is None:
            raise HTTPException(404, "Projeto não encontrado.")
        return item

    def public_file(project, path):
        return f"/api/projects/{project.id}/files/{path}"

    def summary(project, db):
        scene = db.scalar(select(Scene).where(Scene.project_id == project.id).order_by(Scene.start_ms).limit(1))
        data = fields(project, "job", "output_dir", "original_video_path")
        data["thumbnail_url"] = public_file(project, scene.thumbnail_path) if scene else None
        data["has_video"] = project.original_video_path is not None
        data["has_output"] = project.output_dir is not None
        return data

    def change(db, project, target, **values):
        changed = db.execute(update(Project).where(Project.id == project.id, Project.status == project.status)
                             .values(status=target, **values)).rowcount
        if not changed:
            raise HTTPException(409, "O estado do projeto mudou. Atualize a página e tente novamente.")

    def stage_rows(db, project):
        return [db.get(ProcessingStage, (project.id, name)) for name in STAGES]

    def ensure_result(project):
        if not project.output_dir:
            raise HTTPException(404, "O projeto ainda não possui um resultado publicado.")

    def ensure_idle(project):
        if project.status in ACTIVE:
            raise HTTPException(409, "Aguarde a operação em andamento.")

    def queue(db, project, job, stages):
        ensure_idle(project)
        change(db, project, "queued", job=job, current_stage=None, error_message=None)
        completed = 0
        for row in stage_rows(db, project):
            if row.name in stages:
                row.status = "pending"
                row.started_at = row.finished_at = row.error_message = None
            completed += row.status == "complete"
        project.progress = round(completed / len(STAGES) * 100)
        db.commit()
        return {"status": "queued"}

    @app.get("/api/health")
    def health():
        return {"status": "ok", "provider_mode": settings.provider_mode}

    @app.post("/api/projects", status_code=201)
    def create_project(body: ProjectCreate, db=Depends(session)):
        project = Project(id=uuid4().hex, name=body.name)
        db.add(project)
        db.flush()
        db.add_all(ProcessingStage(project_id=project.id, name=name) for name in STAGES)
        db.commit()
        return summary(project, db)

    @app.get("/api/projects")
    def list_projects(db=Depends(session)):
        return [summary(item, db) for item in db.scalars(select(Project).order_by(Project.created_at.desc()))]

    @app.get("/api/projects/{project_id}")
    def detail(project_id: str, db=Depends(session)):
        return summary(get_project(project_id, db), db)

    @app.delete("/api/projects/{project_id}", status_code=204)
    def delete_project(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        ensure_idle(project)
        change(db, project, "deleting")
        db.delete(project)
        db.commit()
        root = settings.storage_dir / project.id
        if root.exists():
            shutil.rmtree(root)
        return Response(status_code=204)

    @app.post("/api/projects/{project_id}/upload")
    def upload(project_id: str, file: UploadFile, db=Depends(session)):
        project = get_project(project_id, db)
        ensure_idle(project)
        if project.original_video_path:
            raise HTTPException(409, "Este projeto já possui um vídeo. Crie outro projeto para um novo arquivo.")
        if not file.filename or Path(file.filename).suffix.lower() != ".mp4":
            raise HTTPException(422, "Selecione um arquivo MP4.")
        if file.size is not None and file.size > upload_limit:
            raise HTTPException(413, f"O arquivo excede {settings.max_upload_mb} MB.")
        change(db, project, "uploading")
        db.commit()
        root = settings.storage_dir / project.id
        pending = root / "upload.tmp.mp4"
        try:
            root.mkdir(parents=True, exist_ok=True)
            size = 0
            with pending.open("wb") as out:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > upload_limit:
                        raise HTTPException(413, f"O arquivo excede {settings.max_upload_mb} MB.")
                    out.write(chunk)
            metadata = validate(pending, settings.max_duration_ms)
            pending.replace(root / "original.mp4")
        except Exception as error:
            pending.unlink(missing_ok=True)
            change(db, project, "draft")
            db.commit()
            if isinstance(error, MediaError):
                raise HTTPException(422, str(error)) from error
            raise
        change(db, project, "uploaded", original_video_path="original.mp4",
               duration_ms=metadata["duration_ms"], video_metadata=metadata)
        db.commit()
        return summary(project, db)

    @app.post("/api/projects/{project_id}/process", status_code=202)
    def process(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        if not project.original_video_path:
            raise HTTPException(409, "Envie um vídeo antes de iniciar.")
        if project.status == "complete":
            raise HTTPException(409, "O pipeline já foi concluído.")
        return queue(db, project, project.job or new_job("initial"), ())

    @app.get("/api/projects/{project_id}/status")
    def status(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        return {**summary(project, db), "stages": [fields(row) for row in stage_rows(db, project)]}

    @app.get("/api/projects/{project_id}/scenes")
    def scenes(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        return [{**fields(row), "duration_ms": row.end_ms - row.start_ms,
                 "thumbnail_url": public_file(project, row.thumbnail_path),
                 "video_url": public_file(project, row.video_path),
                 "frame_urls": [public_file(project, path) for path in row.frames]}
                for row in project_rows(db, Scene, project, Scene.start_ms)]

    @app.get("/api/projects/{project_id}/speech-intervals")
    def speech(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        return [fields(row) for row in project_rows(db, SpeechInterval, project, SpeechInterval.start_ms)]

    @app.get("/api/projects/{project_id}/windows")
    def windows(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        path = settings.storage_dir / project.id / "windows.json"
        return [dict(start_ms=start, end_ms=end) for start, end in json.loads(path.read_text())] if path.exists() else []

    @app.get("/api/projects/{project_id}/descriptions")
    def descriptions(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        return [{**row, "audio_url": public_file(project, row["audio_path"]) if row["audio_path"] else None}
                for row in serialize_descriptions(db, project)]

    def revise(description_id, action, db, **payload):
        row = db.get(AudioDescription, description_id)
        if row is None:
            raise HTTPException(404, "Descrição não encontrada.")
        project = get_project(row.project_id, db)
        if project.status != "complete":
            raise HTTPException(409, "Aguarde a conclusão do processamento para revisar descrições.")
        return queue(db, project, new_job(action, description_id=description_id, **payload), REVISION_STAGES)

    @app.patch("/api/descriptions/{description_id}", status_code=202)
    def edit(description_id: int, body: DescriptionEdit, db=Depends(session)):
        return revise(description_id, "edit", db, **body.model_dump())

    @app.delete("/api/descriptions/{description_id}", status_code=202)
    def delete_description(description_id: int, db=Depends(session)):
        return revise(description_id, "delete", db)

    @app.post("/api/descriptions/{description_id}/regenerate", status_code=202)
    def regenerate(description_id: int, db=Depends(session)):
        return revise(description_id, "regenerate", db)

    @app.post("/api/projects/{project_id}/repackage", status_code=202)
    def repackage(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        if project.status != "complete":
            raise HTTPException(409, "O processamento precisa ser concluído para reempacotar.")
        return queue(db, project, new_job("repackage"), PACKAGE_STAGES)

    @app.get("/api/projects/{project_id}/metrics")
    def metrics(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        rows = project_rows(db, AudioDescription, project)
        used = [row for row in rows if row.status == "scheduled"]
        intervals = project_rows(db, SpeechInterval, project)
        narrated = sum(row.audio_duration_ms for row in used)
        colliding = sum(overlap((row.playback_start_ms, row.playback_end_ms), (speech.start_ms, speech.end_ms))
                        for row in used for speech in intervals)
        delays = [row.playback_start_ms - row.source_start_ms for row in used]
        times = {row.name: round((datetime.fromisoformat(row.finished_at) -
                                 datetime.fromisoformat(row.started_at)).total_seconds() * 1000)
                 for row in stage_rows(db, project) if row.finished_at and row.started_at}
        return {
            "scenes": len(project_rows(db, Scene, project)), "generated": len(rows), "used": len(used),
            "discarded": sum(row.status == "rejected" for row in rows), "narrated_ms": narrated,
            "coverage_percent": round(100 * narrated / (project.duration_ms or 1), 2),
            "speech_overlap_percent": round(100 * colliding / (narrated or 1), 2),
            "stage_times_ms": times, "total_processing_ms": sum(times.values()),
            "ai_requests": project.ai_requests,
            "mean_delay_ms": round(sum(delays) / len(delays)) if delays else None,
            "delays_ms": delays,
        }

    @app.get("/api/projects/{project_id}/manifest.mpd")
    def manifest(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        ensure_result(project)
        path = settings.storage_dir / project.id / project.output_dir / "manifest.mpd"
        root = ET.parse(path).getroot()
        base = ET.Element(f"{{{NS}}}BaseURL")
        base.text = f"files/{project.output_dir}/"
        root.insert(0, base)
        return Response(ET.tostring(root, encoding="utf-8", xml_declaration=True),
                        media_type="application/dash+xml", headers={"Cache-Control": "no-store"})

    @app.get("/api/projects/{project_id}/events")
    def events(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        ensure_result(project)
        return json.loads((settings.storage_dir / project.id / project.output_dir / "events.json").read_text())

    @app.get("/api/projects/{project_id}/artifacts")
    def artifacts(project_id: str, db=Depends(session)):
        project = get_project(project_id, db)
        return [{**fields(row), "url": public_file(project, row.path)}
                for row in project_rows(db, ProcessingArtifact, project)]

    @app.get("/api/projects/{project_id}/files/{file_path:path}")
    def files(project_id: str, file_path: str, download: bool = False, db=Depends(session)):
        project = get_project(project_id, db)
        root = (settings.storage_dir / project.id).resolve()
        path = (root / file_path).resolve()
        if not path.is_relative_to(root) or not path.is_file() or path.suffix not in {".mp4", ".m4s", ".wav", ".jpg", ".mpd", ".json"}:
            raise HTTPException(404, "Arquivo não encontrado.")
        kinds = {".m4s": "video/iso.segment", ".mpd": "application/dash+xml", ".wav": "audio/wav"}
        return FileResponse(path, media_type=kinds.get(path.suffix), filename=path.name if download else None)

    return app
