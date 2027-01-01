"""Resolve the local FFmpeg binary for Whisper, pydub and the API."""

import os
from pathlib import Path
import shutil
import sys


def configure():
    os.environ.setdefault("DEEPFACE_BACKEND_ENGINE", "pytorch")
    if shutil.which("ffmpeg"):
        return
    try:
        import imageio_ffmpeg

        source = Path(imageio_ffmpeg.get_ffmpeg_exe())
        folder = Path(sys.prefix) / "interview_media"
        folder.mkdir(exist_ok=True)
        binary = folder / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if not binary.exists():
            shutil.copy2(source, binary)
        os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
    except (ImportError, OSError, RuntimeError):
        print("FFmpeg unavailable. Install FFmpeg on PATH to enable recordings.")


if __name__ == "__main__":
    configure()
    import subprocess

    subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, check=True)
    print("Loading the supplied voice classifier...")
    from validate_voice import run

    run(None)
    print("Preparing Whisper tiny...")
    import whisper

    whisper.load_model("tiny", device="cpu")
    print("Preparing DeepFace emotion detection...")
    from deepface import DeepFace

    DeepFace.build_model("Emotion", task="facial_attribute")
    print("Media checks passed.")
