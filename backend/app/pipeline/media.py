import json
from decimal import ROUND_CEILING, Decimal, InvalidOperation
import subprocess
from fractions import Fraction
from pathlib import Path


class MediaError(RuntimeError):
    pass


def run(program: str, *args) -> str:
    completed = subprocess.run(
        [program, *map(str, args)], capture_output=True, text=True, timeout=900
    )
    if completed.returncode:
        raise MediaError(completed.stderr.strip()[-1500:] or f"{program} falhou.")
    return completed.stdout


def ffmpeg(*args):
    run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args)


def probe(path: Path) -> dict:
    return json.loads(run("ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path))


def milliseconds(seconds) -> int:
    value = Decimal(str(seconds)) * 1000
    if not value.is_finite():
        raise ValueError("Duração inválida.")
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def duration(path: Path) -> int:
    return milliseconds(probe(path)["format"]["duration"])


def seconds(ms: int) -> str:
    return f"{ms / 1000:.3f}"


def validate(path: Path, max_duration_ms: int) -> dict:
    with path.open("rb") as stream:
        if stream.read(8)[4:] != b"ftyp":
            raise MediaError("O arquivo precisa ser um vídeo MP4.")
    data = probe(path)
    video = next((item for item in data["streams"] if item["codec_type"] == "video"
                  and not item.get("disposition", {}).get("attached_pic")), None)
    audio = next((item for item in data["streams"] if item["codec_type"] == "audio"), None)
    if not video or data["format"].get("tags", {}).get("major_brand", "").strip() == "qt":
        raise MediaError("O arquivo precisa conter uma faixa de vídeo MP4.")
    try:
        length = milliseconds(data["format"]["duration"])
    except (KeyError, ValueError, InvalidOperation):
        raise MediaError("Não foi possível determinar a duração do vídeo.") from None
    if not 0 < length <= max_duration_ms:
        raise MediaError(f"A duração deve ser maior que zero e de até {seconds(max_duration_ms)} s.")
    rate = video.get("avg_frame_rate", "0/0")
    return {
        "duration_ms": length, "width": video["width"], "height": video["height"],
        "frame_rate": float(Fraction(rate)) if rate != "0/0" else None,
        "video_codec": video.get("codec_name"), "video_index": video["index"],
        "audio_codec": audio.get("codec_name") if audio else None,
        "audio_index": audio["index"] if audio else None,
        "audio_channels": audio.get("channels") if audio else None,
        "audio_sample_rate": int(audio["sample_rate"]) if audio and "sample_rate" in audio else None,
        "size_bytes": path.stat().st_size,
    }


def normalize(source: Path, root: Path, metadata: dict):
    length = seconds(metadata["duration_ms"])
    ffmpeg("-i", source, "-map", f"0:{metadata['video_index']}", "-an",
           "-vf", "scale=ceil(iw/2)*2:ceil(ih/2)*2,tpad=stop_mode=clone:stop=-1", "-pix_fmt", "yuv420p",
           "-c:v", "libx264", "-preset", "fast", "-force_key_frames", "expr:gte(t,n_forced*2)",
           "-t", length, root / "video.mp4")
    index = metadata["audio_index"]
    inputs = ["-copyts", "-start_at_zero", "-i", source, "-map", f"0:{index}"] if index is not None else [
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
    ]
    ffmpeg(*inputs, "-vn", "-af", "aresample=async=1:first_pts=0,apad", "-t", length,
           "-ar", "48000", "-ac", "2", root / "original.wav")
    ffmpeg("-i", root / "original.wav", "-ar", "16000", "-ac", "1", root / "vad.wav")


def segments(root: Path, length: int, max_scene_ms: int):
    from scenedetect import ContentDetector, detect

    cuts = detect(str(root / "video.mp4"), ContentDetector(), start_in_scene=True)
    boundaries = sorted({0, length, *(min(length, round(end.get_seconds() * 1000)) for _, end in cuts[:-1])})
    scenes = []
    for left, right in zip(boundaries, boundaries[1:]):
        for start in range(left, right, max_scene_ms):
            end = min(start + max_scene_ms, right)
            folder = root / "scenes" / str(len(scenes) + 1)
            folder.mkdir(parents=True, exist_ok=True)
            clip = folder / "segment.mp4"
            ffmpeg("-ss", seconds(start), "-i", root / "video.mp4", "-t", seconds(end - start),
                   "-an", "-vf", "scale='min(720,iw)':-2", "-pix_fmt", "yuv420p",
                   "-c:v", "libx264", "-preset", "fast", "-crf", "25", clip)
            frames = []
            for index, fraction in enumerate((0.2, 0.5, 0.8)):
                frame = folder / f"frame-{index}.jpg"
                ffmpeg("-ss", seconds(start + round((end - start) * fraction)), "-i", root / "video.mp4",
                       "-frames:v", "1", "-vf", "scale='min(480,iw)':-2", "-update", "1", frame)
                if frame.exists():
                    frames.append(str(frame.relative_to(root)))
            if not frames:
                frame = folder / "frame.jpg"
                ffmpeg("-i", clip, "-frames:v", "1", "-update", "1", frame)
                if not frame.exists():
                    raise MediaError("O segmento não contém um quadro decodificável.")
                frames.append(str(frame.relative_to(root)))
            scenes.append(dict(start_ms=start, end_ms=end, thumbnail_path=frames[len(frames) // 2],
                               video_path=str(clip.relative_to(root)), frames=frames))
    return scenes
