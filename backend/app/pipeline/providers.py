import hashlib
import wave
from pathlib import Path
from typing import Protocol

from ..config import Settings
from ..schemas import Candidate, ShortResponse, VisualResponse
from .media import duration, ffmpeg


class VisionProvider(Protocol):
    def describe(self, clip: Path, length: int, context: list[str]) -> list[Candidate]: ...
    def shorten(self, text: str, target_ms: int) -> str: ...


class SpeechDetector(Protocol):
    def detect(self, audio: Path) -> list[tuple[int, int]]: ...


class TTSProvider(Protocol):
    cache_key: str

    def synthesize(self, text: str, output: Path) -> None: ...


class Gemini:
    def __init__(self, settings: Settings):
        from google import genai
        from google.genai import types

        if not settings.gemini_api_key:
            raise RuntimeError("Defina GEMINI_API_KEY para usar o modo real.")
        self.client = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=120_000))
        self.model = settings.gemini_model

    def generate(self, content, schema):
        from google.genai import types

        try:
            response = self.client.models.generate_content(
                model=self.model, contents=content,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_json_schema=schema.model_json_schema(),
                ),
            )
        except Exception as error:
            code = getattr(error, "code", None)
            raise RuntimeError(f"Falha na API Gemini ({code or type(error).__name__}).") from None
        if not response.text:
            raise RuntimeError("O Gemini retornou uma resposta vazia.")
        try:
            return schema.model_validate_json(response.text)
        except ValueError:
            raise RuntimeError("O Gemini retornou JSON incompatível com o esquema.") from None

    def describe(self, clip: Path, length: int, context: list[str]) -> list[Candidate]:
        from google.genai import types

        if clip.stat().st_size > 15_000_000:
            raise RuntimeError("Segmento grande demais para análise inline. Reduza MAX_SCENE_MS.")
        prompt = (
            f"Você é audiodescritor. Analise apenas o vídeo silencioso anexado ({length} ms). "
            "Descreva ações, personagens, expressões, ambientes, objetos e textos visíveis relevantes. "
            "Use português brasileiro no presente, frases concisas e objetivas. "
            "Não invente, não interprete subjetivamente, não antecipe e não reproduza diálogos. "
            "Evite repetir o contexto anterior. Informe início e fim estimados em milissegundos "
            "relativos ao início deste clipe. Retorne uma lista vazia se nada for relevante. "
            f"Contexto anterior: {context[-8:]}"
        )
        video = types.Part.from_bytes(data=clip.read_bytes(), mime_type="video/mp4")
        return self.generate([prompt, video], VisualResponse).descriptions

    def shorten(self, text: str, target_ms: int) -> str:
        return self.generate(
            f"Encurte esta audiodescrição para aproximadamente {target_ms} ms de fala, "
            f"mantendo o fato visual essencial em português brasileiro. Frase: {text}",
            ShortResponse,
        ).description


class Silero:
    def __init__(self, threshold: float):
        from silero_vad import load_silero_vad

        self.model = load_silero_vad()
        self.threshold = threshold

    def detect(self, audio: Path) -> list[tuple[int, int]]:
        import numpy as np
        import torch
        from silero_vad import get_speech_timestamps

        with wave.open(str(audio)) as source:
            if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (16000, 1, 2):
                raise ValueError("O Silero espera PCM mono de 16 bits a 16 kHz.")
            samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
        tensor = torch.from_numpy(samples.astype(np.float32) / 32768)
        speech = get_speech_timestamps(tensor, self.model, sampling_rate=16000, threshold=self.threshold)
        return [(item["start"] // 16, (item["end"] + 15) // 16) for item in speech]


class Piper:
    def __init__(self, path: Path, speed: float):
        from piper import PiperVoice, SynthesisConfig

        if not path.is_file() or not path.with_suffix(".onnx.json").is_file():
            raise RuntimeError("Instale a voz Piper (.onnx e .onnx.json) e configure PIPER_VOICE.")
        model_hash = hashlib.sha256()
        for model_file in (path, path.with_suffix(".onnx.json")):
            with model_file.open("rb") as file:
                model_hash.update(hashlib.file_digest(file, "sha256").digest())
        self.voice = PiperVoice.load(path)
        self.config = SynthesisConfig(length_scale=1 / speed)
        self.cache_key = f"piper-1.4.1:{model_hash.hexdigest()}:{speed}"

    def synthesize(self, text: str, output: Path) -> None:
        with wave.open(str(output), "wb") as wav:
            self.voice.synthesize_wav(text, wav, syn_config=self.config)


class DemoVision:
    def describe(self, clip: Path, length: int, context: list[str]) -> list[Candidate]:
        return [Candidate(start_ms=0, end_ms=length, description="Começa um novo plano.", priority="medium")]

    def shorten(self, text: str, target_ms: int) -> str:
        return "Novo plano."


class DemoSpeech:
    def detect(self, audio: Path) -> list[tuple[int, int]]:
        return []


class DemoTTS:
    def __init__(self, speed: float):
        self.speed = speed
        self.cache_key = f"demo-tone-v1:{speed}"

    def synthesize(self, text: str, output: Path) -> None:
        length = max(0.35, len(text.split()) * 0.29 / self.speed)
        ffmpeg("-f", "lavfi", "-i", f"sine=f=500:d={length}", "-af", "volume=0.25", output)


def synthesized(provider: TTSProvider, root: Path, text: str) -> tuple[str, int]:
    key = hashlib.sha256(f"{provider.cache_key}:{text}".encode()).hexdigest()
    folder = root / "narrations"
    folder.mkdir(exist_ok=True)
    path = folder / f"{key}.wav"
    if not path.exists():
        temporary = folder / f"{key}.tmp.wav"
        try:
            provider.synthesize(text, temporary)
            if duration(temporary) <= 0:
                raise ValueError("A síntese retornou um áudio vazio.")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return str(path.relative_to(root)), duration(path)
