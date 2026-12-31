"""Shared synthetic audio fixture factories (never commit generated media)."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest


def _write_wav(path: Path, duration: float, sample_rate: int, channels: int, freq: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame_count = max(1, int(duration * sample_rate))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        frames = bytearray()
        for index in range(frame_count):
            sample = int(12000 * math.sin(2 * math.pi * freq * index / sample_rate))
            for channel in range(channels):
                value = sample if channel == 0 else int(sample * 0.5)
                frames.extend(struct.pack("<h", max(-32768, min(32767, value))))
        handle.writeframes(bytes(frames))


@pytest.fixture(scope="session")
def make_audio(tmp_path_factory):
    """Return a factory that writes synthetic audio into a destination path.

    Templates are generated once per unique configuration per test session and
    copied as bytes, keeping tests small and fast.
    """
    cache_dir = tmp_path_factory.mktemp("audio_templates")
    cache: dict[tuple, bytes] = {}
    extensions = {"wav": ".wav", "flac": ".flac", "mp3": ".mp3", "m4a": ".m4a"}

    def _make(
        dest: Path | str,
        kind: str = "wav",
        bitrate: int | None = None,
        sample_rate: int = 44100,
        channels: int = 2,
        duration: float = 0.25,
        freq: float = 440.0,
    ) -> Path:
        destination = Path(dest)
        if kind not in extensions:
            raise ValueError(f"Unsupported synthetic kind: {kind}")
        key = (kind, bitrate, sample_rate, channels, duration, freq)
        if key not in cache:
            index = len(cache)
            template = cache_dir / f"template_{index}{extensions[kind]}"
            wav_path = cache_dir / f"template_{index}.wav"
            _write_wav(wav_path, duration, sample_rate, channels, freq)
            if kind == "wav":
                template.write_bytes(wav_path.read_bytes())
            else:
                ffmpeg = shutil.which("ffmpeg")
                if not ffmpeg:
                    pytest.skip("FFmpeg is required for synthetic audio fixtures")
                command = [
                    ffmpeg,
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(wav_path),
                    "-vn",
                    "-metadata",
                    f"title=Tone {freq:g}Hz",
                    "-metadata",
                    "artist=Test Artist",
                    "-metadata",
                    "album=Test Album",
                ]
                if kind == "flac":
                    command += ["-c:a", "flac"]
                elif kind == "mp3":
                    command += [
                        "-c:a",
                        "libmp3lame",
                        "-b:a",
                        f"{bitrate or 224}k",
                        "-ar",
                        str(sample_rate),
                        "-ac",
                        str(channels),
                    ]
                elif kind == "m4a":
                    command += [
                        "-c:a",
                        "aac",
                        "-b:a",
                        f"{bitrate or 128}k",
                        "-ar",
                        str(sample_rate),
                        "-ac",
                        str(channels),
                    ]
                command.append(str(template))
                subprocess.run(command, check=True, capture_output=True)
            cache[key] = template.read_bytes()
            try:
                wav_path.unlink()
            except OSError:
                pass
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(cache[key])
        return destination

    return _make
