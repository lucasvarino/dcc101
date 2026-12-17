import json
import xml.etree.ElementTree as ET
from pathlib import Path

from .media import ffmpeg, seconds

SCHEME = "urn:project:audio-description:2026"
NS = "urn:mpeg:dash:schema:mpd:2011"
ROLE = "urn:mpeg:dash:role:2011"
ACCESSIBILITY = "urn:tva:metadata:cs:AudioPurposeCS:2007"
ET.register_namespace("", NS)


def events_for(descriptions, project_id: str) -> list[dict]:
    return [
        dict(id=str(item.id), start_ms=item.playback_start_ms,
             duration_ms=item.playback_end_ms - item.playback_start_ms, text=item.description,
             audio_url=f"/api/projects/{project_id}/files/{item.audio_path}")
        for item in descriptions if item.status == "scheduled"
    ]


def annotate(path: Path, destination: Path, events: list[dict]):
    tree = ET.parse(path)
    period = tree.getroot().find(f"{{{NS}}}Period")
    adaptations = {item.get("id"): item for item in period.findall(f"{{{NS}}}AdaptationSet")}
    for key, role in (("1", "main"), ("2", "description")):
        track = adaptations[key]
        track.set("lang", "pt-BR")
        track.insert(0, ET.Element(f"{{{NS}}}Role", schemeIdUri=ROLE, value=role))
    adaptations["2"].insert(0, ET.Element(f"{{{NS}}}Accessibility", schemeIdUri=ACCESSIBILITY, value="1"))
    stream = ET.Element(f"{{{NS}}}EventStream", schemeIdUri=SCHEME, timescale="1000", value="1")
    period.insert(0, stream)
    for event in events:
        node = ET.SubElement(stream, f"{{{NS}}}Event", {
            "id": event["id"], "presentationTime": str(event["start_ms"]),
            "duration": str(event["duration_ms"]), "messageData": json.dumps(event, ensure_ascii=False),
        })
        node.text = json.dumps(event, ensure_ascii=False)
    tree.write(destination, encoding="utf-8", xml_declaration=True)


def mix(root: Path, output: Path, length: int, descriptions):
    output.mkdir(parents=True, exist_ok=True)
    total = seconds(length)
    inputs = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    filters = ["[0:a]atrim=duration=" + total + "[silence]"]
    labels = ["[silence]"]
    for index, item in enumerate(descriptions, start=1):
        inputs += ["-i", root / item.audio_path]
        label = f"[n{index}]"
        filters.append(f"[{index}:a]aresample=48000,aformat=channel_layouts=stereo,"
                       f"adelay={item.playback_start_ms}:all=1{label}")
        labels.append(label)
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0[narration]")
    narration = output / "narration.wav"
    ffmpeg(*inputs, "-filter_complex", ";".join(filters), "-map", "[narration]", "-t", total, narration)
    ffmpeg("-i", root / "original.wav", "-i", narration, "-filter_complex",
           "[1:a]asplit[side][voice];[side]apad=pad_dur=1[control];[0:a][control]sidechaincompress=threshold=0.025:ratio=3:attack=30:release=250[bed];"
           "[bed][voice]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.92:level=0:latency=1,apad[mixed]",
           "-map", "[mixed]", "-t", total, output / "described.wav")


def package(root: Path, output: Path):
    manifest = output / "manifest.raw.mpd"
    ffmpeg("-i", root / "video.mp4", "-i", root / "original.wav", "-i", output / "described.wav",
           "-map", "0:v:0", "-map", "1:a:0", "-map", "2:a:0", "-c:v", "copy", "-c:a", "aac",
           "-b:a", "128k", "-f", "dash", "-seg_duration", "2", "-use_timeline", "1",
           "-adaptation_sets", "id=0,streams=v id=1,streams=1 id=2,streams=2", manifest)
    ffmpeg("-i", root / "video.mp4", "-i", output / "described.wav", "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", output / "described.mp4")
