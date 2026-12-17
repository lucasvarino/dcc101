import hashlib
import json
import logging
import time
from uuid import uuid4

from sqlalchemy import delete, select, update

from .db import AudioDescription, ProcessingArtifact, ProcessingStage, Project, Scene, SpeechInterval, fields, now
from .pipeline import dash, media, providers, scheduling
from .schemas import VisualResponse

logger = logging.getLogger(__name__)
STAGES = (
    "validation", "metadata", "audio", "segmentation", "vision", "speech", "windows", "planning",
    "synthesis", "duration", "mixing", "packaging", "events", "publish",
)
REVISION_STAGES = ("planning", "synthesis", "duration", "mixing", "packaging", "events", "publish")
PACKAGE_STAGES = ("mixing", "packaging", "events", "publish")
ACTIVE = {"queued", "running", "uploading"}


def project_rows(session, model, project, order=None):
    query = select(model).where(model.project_id == project.id)
    return list(session.scalars(query.order_by(order if order is not None else model.id)))


def serialize_descriptions(session, project):
    return [fields(item) for item in project_rows(session, AudioDescription, project, AudioDescription.source_start_ms)]


class Pipeline:
    def __init__(self, settings, sessions):
        self.settings = settings
        self.sessions = sessions
        self.vision = self.speech = self.tts = None
        self.attempts = 0

    def get_vision(self):
        if self.vision is None:
            self.vision = providers.DemoVision() if self.settings.provider_mode == "demo" else providers.Gemini(self.settings)
        return self.vision

    def get_speech(self):
        if self.speech is None:
            self.speech = (providers.DemoSpeech() if self.settings.provider_mode == "demo"
                           else providers.Silero(self.settings.vad_threshold))
        return self.speech

    def get_tts(self):
        if self.tts is None:
            self.tts = (providers.DemoTTS(self.settings.speech_speed) if self.settings.provider_mode == "demo"
                        else providers.Piper(self.settings.piper_voice, self.settings.speech_speed))
        return self.tts

    def claim_and_run(self):
        with self.sessions.begin() as session:
            project_id = session.scalar(select(Project.id).where(Project.status == "queued").order_by(Project.updated_at))
            if project_id is None:
                return False
            claimed = session.execute(update(Project).where(Project.id == project_id, Project.status == "queued")
                                      .values(status="running")).rowcount
        if claimed:
            self.run(project_id)
        return bool(claimed)

    def run(self, project_id):
        for stage in STAGES:
            with self.sessions.begin() as session:
                project = session.get(Project, project_id)
                record = session.get(ProcessingStage, (project_id, stage))
                if record.status == "complete":
                    continue
                record.status = "running"
                record.started_at = now()
                record.finished_at = record.error_message = None
                project.current_stage = stage
            self.attempts = 0
            try:
                with self.sessions.begin() as session:
                    project = session.get(Project, project_id)
                    record = session.get(ProcessingStage, (project_id, stage))
                    self.perform(session, project, stage)
                    project.ai_requests += self.attempts
                    record.finished_at = now()
                    record.status = "complete"
                    project.progress = round((STAGES.index(stage) + 1) / len(STAGES) * 100)
                logger.info("Projeto %s concluiu %s", project_id, stage)
            except Exception as error:
                logger.exception("Projeto %s falhou em %s", project_id, stage)
                with self.sessions.begin() as session:
                    project = session.get(Project, project_id)
                    record = session.get(ProcessingStage, (project_id, stage))
                    project.ai_requests += self.attempts
                    project.status = record.status = "failed"
                    project.error_message = record.error_message = str(error)[:1600] or type(error).__name__
                    record.finished_at = now()
                return

    def perform(self, session, project, stage):
        root = self.settings.storage_dir / project.id
        output = root / "versions" / project.job["version"]
        source = root / project.original_video_path
        length = project.duration_ms
        mode = self.settings.provider_mode
        if stage == "validation":
            media.validate(source, self.settings.max_duration_ms)
        elif stage == "metadata":
            project.video_metadata = media.validate(source, self.settings.max_duration_ms)
            project.duration_ms = project.video_metadata["duration_ms"]
            project.settings_used = dict(
                mode=mode, vision=self.settings.gemini_model if mode == "real" else "DemoVision",
                vad="Silero VAD" if mode == "real" else "DemoSpeech",
                voice=self.settings.piper_voice.name if mode == "real" else "DemoTTS",
                speech_speed=self.settings.speech_speed, vad_threshold=self.settings.vad_threshold,
            )
        elif stage == "audio":
            media.normalize(source, root, project.video_metadata)
        elif stage == "segmentation":
            for item in media.segments(root, length, self.settings.max_scene_ms):
                session.add(Scene(project_id=project.id, **item))
        elif stage == "vision":
            self.analyze(session, project, root)
        elif stage == "speech":
            if project.video_metadata["audio_index"] is not None:
                for start, end in self.get_speech().detect(root / "vad.wav"):
                    if 0 <= start < min(length, end):
                        session.add(SpeechInterval(project_id=project.id, start_ms=start, end_ms=min(length, end)))
        elif stage == "windows":
            result = self.windows(session, project)
            self.write_json(root / "windows.json", result)
        elif stage == "planning":
            self.apply_revision(session, project, root)
            self.plan(session, project, root)
        elif stage == "synthesis":
            self.synthesize(session, project, root)
        elif stage == "duration":
            self.verify(session, project, root)
        elif stage == "mixing":
            dash.mix(root, output, length, self.scheduled(session, project))
        elif stage == "packaging":
            dash.package(root, output)
        elif stage == "events":
            events = dash.events_for(self.scheduled(session, project), project.id)
            dash.annotate(output / "manifest.raw.mpd", output / "manifest.mpd", events)
            (output / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=2))
            descriptions = serialize_descriptions(session, project)
            (output / "descriptions.json").write_text(json.dumps(descriptions, ensure_ascii=False, indent=2))
        elif stage == "publish":
            session.execute(delete(ProcessingArtifact).where(ProcessingArtifact.project_id == project.id))
            project.output_dir = str(output.relative_to(root))
            for kind, name in (
                ("described_video", "described.mp4"), ("narration_audio", "narration.wav"),
                ("described_audio", "described.wav"), ("descriptions", "descriptions.json"),
                ("manifest", "manifest.mpd"), ("events", "events.json"),
            ):
                session.add(ProcessingArtifact(project_id=project.id, type=kind, path=f"{project.output_dir}/{name}"))
            session.add(ProcessingArtifact(project_id=project.id, type="original_audio", path="original.wav"))
            project.status = "complete"
            project.error_message = None
            project.job = {}

    def scene_candidates(self, scene, root, context, *, refresh=False):
        clip = root / scene.video_path
        identity = ["vision-prompt-v1", self.settings.provider_mode, self.settings.gemini_model, context[-8:]]
        key = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
        path = clip.with_name(f"vision-{key}.json")
        if path.exists() and not refresh:
            return VisualResponse.model_validate_json(path.read_text()).descriptions
        vision = self.get_vision()
        self.attempts += int(self.settings.provider_mode == "real")
        length = scene.end_ms - scene.start_ms
        result = [item for item in vision.describe(clip, length, context) if item.start_ms < length]
        if not refresh:
            self.write_json(path, {"descriptions": [item.model_dump() for item in result]})
        return result

    @staticmethod
    def write_json(path, result):
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(result, ensure_ascii=False))
        temp.replace(path)

    def analyze(self, session, project, root):
        context = []
        for scene in project_rows(session, Scene, project, Scene.start_ms):
            for item in self.scene_candidates(scene, root, context):
                context.append(item.description)
                session.add(AudioDescription(
                    project_id=project.id, scene_id=scene.id, description=item.description, priority=item.priority,
                    source_start_ms=scene.start_ms + item.start_ms,
                    source_end_ms=min(scene.end_ms, scene.start_ms + item.end_ms),
                ))

    def windows(self, session, project):
        return scheduling.free_windows(
            project.duration_ms,
            [(item.start_ms, item.end_ms) for item in project_rows(session, SpeechInterval, project)],
            self.settings.speech_margin_before_ms, self.settings.speech_margin_after_ms, self.settings.min_gap_ms,
        )

    def apply_revision(self, session, project, root):
        revision = project.job
        action = revision["action"]
        if action in {"edit", "delete", "regenerate"}:
            item = session.get(AudioDescription, revision["description_id"])
            if action == "delete":
                session.delete(item)
                return
            if action == "edit":
                item.description = revision["description"]
                item.priority = revision.get("priority") or item.priority
            else:
                scene = session.get(Scene, item.scene_id)
                previous = [row.description for row in project_rows(session, AudioDescription, project, AudioDescription.source_start_ms)
                            if row.source_start_ms < scene.start_ms]
                candidates = self.scene_candidates(scene, root, previous, refresh=True)
                if not candidates:
                    item.status = "rejected"
                    item.rejection_reason = "O modelo não identificou um acontecimento visual relevante na regeneração."
                    self.clear_placement(item)
                    return
                candidate = min(candidates, key=lambda row: abs(scene.start_ms + row.start_ms - item.source_start_ms))
                item.description = candidate.description
                item.priority = candidate.priority
                item.source_start_ms = scene.start_ms + candidate.start_ms
                item.source_end_ms = min(scene.end_ms, scene.start_ms + candidate.end_ms)
            self.clear_placement(item)
            item.status = "candidate"
            item.rejection_reason = None

    @staticmethod
    def clear_placement(item):
        item.playback_start_ms = item.playback_end_ms = item.audio_duration_ms = item.audio_path = None

    @staticmethod
    def scheduled(session, project):
        return [item for item in project_rows(session, AudioDescription, project, AudioDescription.playback_start_ms)
                if item.status == "scheduled"]

    def plan(self, session, project, root):
        rows = project_rows(session, AudioDescription, project)
        windows = json.loads((root / "windows.json").read_text())
        pending = sorted((item for item in rows if item.status == "candidate"),
                         key=lambda item: (scheduling.PRIORITIES[item.priority], *scheduling.chronology(item)))
        plan = []
        for item in pending:
            available = scheduling.eligible(
                windows, item.source_start_ms, self.settings.max_delay_ms, 0, project.duration_ms,
            )
            if not available:
                item.status = "rejected"
                item.rejection_reason = "Sem janela livre próxima ao acontecimento."
                continue
            plan.append({"id": item.id, "estimated_ms": scheduling.estimate(item.description, self.settings.speech_speed)})
        self.write_json(root / "plan.json", plan)

    def synthesize(self, session, project, root):
        scheduled = self.scheduled(session, project)
        windows = json.loads((root / "windows.json").read_text())
        for planned in json.loads((root / "plan.json").read_text()):
            item = session.get(AudioDescription, planned["id"])
            earliest, latest = scheduling.narration_bounds(item, scheduled, project.duration_ms)
            available = scheduling.eligible(windows, item.source_start_ms, self.settings.max_delay_ms, earliest, latest)
            if not available:
                item.status = "rejected"
                item.rejection_reason = "Sem janela próxima ao acontecimento e compatível com as demais narrações."
                continue
            text, audio, length, position = self.fit(item.description, planned["estimated_ms"], available, root)
            if position is None:
                item.status = "rejected"
                item.rejection_reason = "A narração excede as janelas disponíveis mesmo após o encurtamento."
                continue
            item.description = text
            item.audio_path, item.audio_duration_ms = audio, length
            item.playback_start_ms, item.playback_end_ms = position
            item.status = "scheduled"
            scheduled.append(item)

    def fit(self, text, estimate, available, root):
        maximum = max(end - start for start, end in available)
        original = text
        shortened = False
        if estimate > maximum:
            text = self.shorten(text, maximum)
            shortened = True
        tts = self.get_tts()
        audio, length = providers.synthesized(tts, root, text)
        position = scheduling.placement(available, length)
        if position is None and not shortened:
            text = self.shorten(original, maximum)
            if text != original:
                audio, length = providers.synthesized(tts, root, text)
                position = scheduling.placement(available, length)
        elif position is None and text != original:
            audio, length = providers.synthesized(tts, root, original)
            position = scheduling.placement(available, length)
            text = original
        return text, audio, length, position

    def shorten(self, text, maximum):
        vision = self.get_vision()
        self.attempts += int(self.settings.provider_mode == "real")
        short = vision.shorten(text, maximum)
        return short if len(short) < len(text) else text

    def verify(self, session, project, root):
        previous_end = 0
        windows = self.windows(session, project)
        for item in self.scheduled(session, project):
            start, end = item.playback_start_ms, item.playback_end_ms
            if start < previous_end or end - start != media.duration(root / item.audio_path) or not any(
                left <= start < end <= right for left, right in windows
            ):
                raise RuntimeError(f"Falha na validação temporal da descrição {item.id}.")
            previous_end = end


def new_job(action, **payload):
    return dict(action=action, version=uuid4().hex, **payload)


def main():
    from .config import Settings
    from .db import database

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    sessions = database(settings.storage_dir)
    with sessions.begin() as session:
        session.execute(update(Project).where(Project.status == "running").values(status="queued"))
    worker = Pipeline(settings, sessions)
    while True:
        if not worker.claim_and_run():
            time.sleep(0.5)


if __name__ == "__main__":
    main()
