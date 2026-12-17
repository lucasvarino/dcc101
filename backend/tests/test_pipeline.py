import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.db import database
from app.jobs import Pipeline
from app.main import create_app
from app.pipeline.dash import NS, SCHEME
from app.pipeline.media import duration, milliseconds, probe, seconds
from app.pipeline.scheduling import eligible, free_windows, overlap, placement
from app.schemas import VisualResponse


def test_windows_merge_and_clamp_margins():
    assert free_windows(7000, [(600, 2000), (2100, 3000), (6100, 8000)], 250, 150, 500) == [(3150, 5850)]
    assert free_windows(4000, [], 250, 250, 500) == [(0, 4000)]


def test_position_uses_actual_duration_and_chronological_bounds():
    windows = eligible([(0, 1000), (2000, 6000), (10000, 12000)], 800, 2500, 950, 4500)
    assert windows == [(950, 1000), (2000, 4500)]
    assert placement(windows, 2500) == (2000, 4500)
    assert placement(windows, 2501) is None
    assert overlap((0, 10), (10, 20)) == 0
    assert overlap((0, 12), (10, 20)) == 2


def test_millisecond_conversions_and_json_validation():
    assert milliseconds("0.1234") == 124
    assert seconds(124) == "0.124"
    assert VisualResponse.model_validate_json('{"descriptions": []}').descriptions == []
    with pytest.raises(ValidationError):
        VisualResponse.model_validate_json(
            '{"descriptions":[{"start_ms":1000,"end_ms":900,"description":"Existe um plano.","priority":"high"}]}'
        )


@pytest.fixture
def project(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg e FFprobe são necessários para esta integração.")
    sample = tmp_path / "sample.mp4"
    subprocess.run(["sh", str(Path(__file__).resolve().parents[2] / "scripts/demo-video.sh"), str(sample)], check=True)
    settings = Settings(storage_dir=tmp_path / "storage", provider_mode="demo", max_upload_mb=1)
    client = TestClient(create_app(settings))
    worker = Pipeline(settings, database(settings.storage_dir))
    project = client.post("/api/projects", json={"name": "Demonstração"}).json()
    return client, worker, settings, project["id"], sample


def test_upload_validate_process_dash_and_revise(project):
    client, worker, settings, project_id, sample = project
    prefix = f"/api/projects/{project_id}"
    assert client.post(prefix + "/upload", files={"file": ("bad.mp4", b"not an mp4")}).status_code == 422
    assert client.post(prefix + "/upload", files={"file": ("big.mp4", b"a" * 1_000_001)}).status_code == 413
    with sample.open("rb") as source:
        assert client.post(prefix + "/upload", files={"file": ("sample.mp4", source)}).status_code == 200
    assert client.post(prefix + "/process").status_code == 202
    assert client.post(prefix + "/process").status_code == 409
    assert worker.claim_and_run()
    status = client.get(prefix + "/status").json()
    assert status["status"] == "complete", status
    assert all(row["status"] == "complete" for row in status["stages"])
    assert len(client.get(prefix + "/scenes").json()) == 2
    rows = client.get(prefix + "/descriptions").json()
    assert len(rows) == 2 and all(row["status"] == "scheduled" for row in rows)
    assert client.get(prefix + "/metrics").json()["speech_overlap_percent"] == 0

    mpd = client.get(prefix + "/manifest.mpd")
    assert mpd.headers["content-type"] == "application/dash+xml"
    tree = ET.fromstring(mpd.content)
    period = tree.find(f"{{{NS}}}Period")
    assert len(period.findall(f"{{{NS}}}AdaptationSet")) == 3
    assert period.find(f"{{{NS}}}AdaptationSet[@id='2']/{{{NS}}}Role").get("value") == "description"
    event_stream = period.find(f"{{{NS}}}EventStream")
    assert event_stream.get("schemeIdUri") == SCHEME
    events = client.get(prefix + "/events").json()
    assert [int(event.get("presentationTime")) for event in event_stream] == [e["start_ms"] for e in events]
    assert client.get(events[0]["audio_url"], headers={"Range": "bytes=0-99"}).status_code == 206
    artifacts = {row["type"]: row for row in client.get(prefix + "/artifacts").json()}
    root = settings.storage_dir / project_id
    for kind in ("narration_audio", "original_audio", "described_audio"):
        assert duration(root / artifacts[kind]["path"]) == status["duration_ms"]
    assert len(probe(root / artifacts["described_video"]["path"])["streams"]) == 2
    base_path = tree.findtext(f"{{{NS}}}BaseURL")
    init = next((root / artifacts["manifest"]["path"]).parent.glob("init-*.m4s"))
    assert client.get(prefix + "/" + base_path + init.name).status_code == 200
    assert client.get(artifacts["descriptions"]["url"] + "?download=true").json()[0]["id"] == rows[0]["id"]

    target = "/api/descriptions/" + str(rows[0]["id"])
    assert client.patch(target, json={"description": "Uma forma surge."}).status_code == 202
    assert worker.claim_and_run()
    revised = client.get(prefix + "/descriptions").json()
    assert revised[0]["description"] == "Uma forma surge."
    assert revised[1] == rows[1]
    assert client.get(prefix + "/status").json()["stages"][4] == status["stages"][4]
    assert client.post(target + "/regenerate").status_code == 202
    assert worker.claim_and_run()
    assert client.get(prefix + "/descriptions").json()[0]["description"] == rows[0]["description"]
    assert client.delete(target).status_code == 202
    assert worker.claim_and_run()
    assert len(client.get(prefix + "/events").json()) == 1
    assert client.post(prefix + "/repackage").status_code == 202
    assert worker.claim_and_run()
    assert client.delete(prefix).status_code == 204
    assert client.get(prefix).status_code == 404


def test_retry_skips_completed_stages(project, monkeypatch):
    client, worker, _, project_id, sample = project
    prefix = f"/api/projects/{project_id}"
    client.post(prefix + "/upload", files={"file": ("sample.mp4", sample.read_bytes())})
    client.post(prefix + "/process")
    original = worker.analyze

    def fail(*args):
        raise RuntimeError("Falha de teste")

    monkeypatch.setattr(worker, "analyze", fail)
    assert worker.claim_and_run()
    failed = client.get(prefix + "/status").json()
    assert failed["status"] == "failed"
    assert failed["current_stage"] == "vision"
    monkeypatch.setattr(worker, "analyze", original)
    assert client.post(prefix + "/process").status_code == 202
    assert worker.claim_and_run()
    retried = client.get(prefix + "/status").json()
    assert retried["status"] == "complete"
    assert retried["stages"][:4] == failed["stages"][:4]


def test_speech_blocks_descriptions_and_keeps_rejection_reasons(project, monkeypatch):
    client, worker, _, project_id, sample = project
    prefix = f"/api/projects/{project_id}"
    detector = worker.get_speech()
    monkeypatch.setattr(detector, "detect", lambda _: [(0, 3850), (5950, 8000)])
    client.post(prefix + "/upload", files={"file": ("sample.mp4", sample.read_bytes())})
    client.post(prefix + "/process")
    assert worker.claim_and_run()
    assert client.get(prefix + "/status").json()["status"] == "complete"
    assert client.get(prefix + "/windows").json() == [{"start_ms": 4100, "end_ms": 5700}]
    rows = client.get(prefix + "/descriptions").json()
    assert all(row["playback_start_ms"] >= 4100 for row in rows if row["status"] == "scheduled")
    assert client.get(prefix + "/metrics").json()["speech_overlap_percent"] == 0

    row = rows[-1]
    assert row["status"] == "rejected" and row["rejection_reason"]
    response = client.patch(f"/api/descriptions/{row['id']}", json={"description": "Plano."})
    assert response.status_code == 202
    assert worker.claim_and_run()
    assert client.get(prefix + "/status").json()["status"] == "complete"
    revised = client.get(prefix + "/descriptions").json()
    assert revised[0] == rows[0]
    assert revised[-1]["status"] == "scheduled"
    assert revised[-1]["playback_start_ms"] == rows[0]["playback_end_ms"]
