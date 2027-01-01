"""Local, single-worker interview API. One private directory per interview."""

import base64
import hashlib
import json
import secrets
import subprocess
import time
import wave
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from pymongo.errors import DuplicateKeyError, PyMongoError

from auth import create_access_token, get_current_user, hash_password, verify_password
from config import settings
from database import get_db
from media_setup import configure
from practice import assess
from question_engine import QuestionEngine, gemini_client
from resume_context import extract, focus
from resume_parser import ResumeParser
from vocab import analyze_vocabulary

configure()
ROOT = Path(settings.ROOT_DIR)
DATA = ROOT / "interviews"
LIMIT = 180
locks = [Lock() for _ in range(256)]
speech_lock = Lock()
vision_lock = Lock()
app = FastAPI(title="Multimodal Interview", version="5.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1)


class Registration(Login):
    email: EmailStr


def users():
    db = get_db()
    if not db.is_connected:
        raise HTTPException(503, "Accounts need MongoDB. You can continue as a guest.")
    return db.users_collection


def token_for(name, email):
    return dict(
        username=name,
        token_type="bearer",
        access_token=create_access_token({"sub": name, "email": email}),
    )


@app.post("/api/register")
def register(data: Registration):
    if (
        len(data.password.encode()) > 72
        or not data.username.strip()
        or data.username == "Guest_User"
    ):
        raise HTTPException(
            400, "Choose a valid username and password of at most 72 bytes."
        )
    try:
        users().insert_one(
            dict(
                username=data.username,
                email=data.email,
                password=hash_password(data.password),
                created_at=datetime.now(),
            )
        )
    except DuplicateKeyError:
        raise HTTPException(409, "Username or email already registered.")
    return token_for(data.username, data.email)


@app.post("/api/login")
def login(data: Login):
    user = users().find_one({"username": data.username})
    if not user or not verify_password(data.password, user["password"]):
        raise HTTPException(401, "Invalid username or password.")
    return token_for(user["username"], user["email"])


@app.get("/api/db-status")
def status():
    return {"is_connected": get_db().is_connected}


def archive(collection, document):
    db = get_db()
    if db.is_connected:
        try:
            return str(
                db.db[collection]
                .insert_one({**document, "created_at": datetime.now()})
                .inserted_id
            )
        except PyMongoError:
            print("MongoDB archive failed. Local files retained.")


def read_upload(file, mb):
    limit = mb * 1024**2
    data = file.file.read(limit + 1)
    if not data or len(data) > limit:
        raise HTTPException(400, f"Please upload a nonempty file up to {mb} MB.")
    return data


def save(folder, state):
    tmp = folder / "state.tmp"
    tmp.write_text(json.dumps(state), encoding="utf8")
    tmp.replace(folder / "state.json")


def session(x_interview_id: str = Header(..., min_length=43, max_length=43)):
    key = hashlib.sha256(x_interview_id.encode()).hexdigest()
    folder = DATA / key
    if not (folder / "state.json").exists():
        raise HTTPException(404, "Interview not found. Start again.")
    return folder, locks[int(key[:2], 16)]


def load(folder):
    return json.loads((folder / "state.json").read_text(encoding="utf8"))


@app.post("/api/upload-resume")
def upload_resume(
    file: UploadFile | None = File(None),
    job_description: str = Form("", max_length=5000),
    question_limit: int = Form(3, ge=1, le=8),
    use_ai: bool = Form(False),
    introduction: bool = Form(False),
    full_length: bool = Form(False),
    sample: bool = Form(False),
    interview_mode: Literal["technical", "behavioral"] = Form("technical"),
    user=Depends(get_current_user),
):
    name = user["username"] if user else "Guest_User"
    if sample:
        data = (ROOT / "sample_resume.pdf").read_bytes()
        filename = "sample_resume.pdf"
    elif file:
        data = read_upload(file, 5)
        filename = file.filename or ""
    else:
        raise HTTPException(400, "Choose a resume or use the sample.")
    try:
        raw, analysis = ResumeParser.parse_file(data, filename)
    except Exception:
        raise HTTPException(400, "Upload a readable PDF or DOCX resume.")
    if not raw.strip():
        raise HTTPException(400, "No text found. Use a text-based PDF or DOCX.")
    report = ResumeParser.generate_full_resume_understanding(
        raw, analysis, username=name
    )
    token = secrets.token_urlsafe(32)
    folder = DATA / hashlib.sha256(token.encode()).hexdigest()
    folder.mkdir(parents=True, mode=0o700)
    (folder / "parsed_resume.txt").write_text(report, encoding="utf8")
    jd = job_description.strip()
    state = dict(
        username=name,
        mode=interview_mode,
        raw_text=raw,
        questions=[],
        topics=[],
        jd=jd,
        focus=focus(raw, jd),
        profile=extract(raw),
        limit=question_limit,
        ai=bool(use_ai and gemini_client is not None),
        media=[],
        user_id=str(user["_id"]) if user else None,
        answers=[],
        emotions={},
    )
    state["seconds"] = 900 if full_length else LIMIT
    first = QuestionEngine.generate_next_contextual_question(
        state, introduction and question_limit > 1
    )
    archive(
        "resumes",
        dict(
            username=name,
            original_filename=filename,
            analysis=analysis,
            raw_text=raw,
            interview_mode=interview_mode,
            interview=folder.name,
        ),
    )
    state["deadline"] = time.time() + state["seconds"]
    save(folder, state)
    return dict(
        status="success",
        deadline=state["deadline"],
        seconds=state["seconds"],
        focus=state["focus"],
        ai=state["ai"],
        interview_id=token,
        original_filename=filename,
        analysis=analysis,
        interview_mode=interview_mode,
        full_report=report,
        first_question=first,
    )


class Frame(BaseModel):
    frame: str = Field(max_length=2_000_000)


@app.post("/api/analyze-frame")
def analyze_frame(payload: Frame, current=Depends(session)):
    folder, lock = current
    with lock:
        ensure_open(load(folder))
    try:
        import cv2
        import numpy as np
        from deepface import DeepFace

        data = base64.b64decode(payload.frame.split(",", 1)[1], validate=True)
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        with vision_lock:
            faces = DeepFace.analyze(
                image, actions=["emotion"], enforce_detection=True, silent=True
            )
        emotion = (faces[0] if isinstance(faces, list) else faces)[
            "dominant_emotion"
        ].capitalize()
    except Exception:
        return {"emotion": "Unavailable"}
    with lock:
        state = load(folder)
        if (
            time.time() < state["deadline"]
            and "result" not in state
            and len(state["answers"]) < state["limit"]
        ):
            counts = state["emotions"]
            counts[emotion] = counts.get(emotion, 0) + 1
            save(folder, state)
    return {"emotion": emotion}


@lru_cache(maxsize=1)
def speech_model():
    import whisper

    return whisper.load_model("tiny")


def transcribe(path):
    try:
        with speech_lock:
            text = speech_model().transcribe(str(path))["text"].strip()
    except Exception:
        raise HTTPException(
            503, "Transcription failed. Check Whisper, its tiny model and FFmpeg."
        )
    if not text:
        raise HTTPException(422, "No speech detected. Please record again.")
    return text


def convert(data, path):
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-protocol_whitelist",
                "pipe",
                "-i",
                "pipe:0",
                "-t",
                "301",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(path),
            ],
            input=data,
            capture_output=True,
            timeout=45,
            check=True,
        )
    except FileNotFoundError:
        raise HTTPException(503, "Install FFmpeg and add it to PATH.")
    except subprocess.SubprocessError:
        raise HTTPException(400, "Cannot decode recording. Please record again.")
    if path.stat().st_size > 300 * 32000 + 1024:
        raise HTTPException(413, "Keep each answer within five minutes.")


def ensure_open(s):
    if "result" in s or len(s["answers"]) >= s["limit"] or time.time() >= s["deadline"]:
        raise HTTPException(409, "Interview closed. Open your report.")


def submit(current, n, text=None, data=None):
    folder, lock = current
    with lock:
        s = load(folder)
        ensure_open(s)
        if n != len(s["answers"]) + 1:
            raise HTTPException(409, "Answer is out of sequence.")
        path = folder / f"q{n}.wav"
        if data is not None:
            temp = folder / "pending.wav"
            try:
                convert(data, temp)
                with wave.open(str(temp)) as wav:
                    duration = wav.getnframes() / wav.getframerate()
                if duration > s["seconds"] - sum(s["media"]):
                    raise HTTPException(413, "Recording exceeds the session budget.")
                text = transcribe(temp)
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
        else:
            duration = 0
        s["media"].append(duration)
        s["answers"].append(text)
        path.with_suffix(".txt").write_text(text, encoding="utf8")
        next_q = None
        if n < s["limit"] and time.time() < s["deadline"]:
            next_q = QuestionEngine.generate_next_contextual_question(s)
            if time.time() >= s["deadline"]:
                next_q = None
        save(folder, s)
        return dict(
            status="success",
            transcription=text,
            next_question=next_q,
            question_count=n,
            next_count=n + 1,
            is_completed=next_q is None,
            remaining=max(0, s["deadline"] - time.time()),
        )


@app.post("/api/upload-audio")
def upload_audio(
    audio: UploadFile = File(...),
    question_count: int = Form(...),
    current=Depends(session),
):
    return submit(current, question_count, data=read_upload(audio, 25))


class Answer(BaseModel):
    question_count: int
    text: str = Field(min_length=1, max_length=4000)


@app.post("/api/answer")
def answer(body: Answer, current=Depends(session)):
    if not body.text.strip():
        raise HTTPException(422, "Enter an answer.")
    return submit(current, body.question_count, text=body.text.strip())


def voice_score(folder):
    try:
        from Audiotest import predict_voice_confidence

        return predict_voice_confidence(str(folder))
    except Exception:
        return {"prediction": "unknown", "message": "Voice model unavailable."}


@app.post("/api/evaluate-interview")
def evaluate(finish: bool = False, current=Depends(session)):
    folder, lock = current
    with lock:
        state = load(folder)
        if "result" in state:
            return state["result"]
        n = len(state["answers"])
        expired = time.time() >= state["deadline"]
        if not finish and not expired and n < state["limit"]:
            raise HTTPException(409, "Finish the interview first.")
        stamp = datetime.now().isoformat(timespec="seconds")
        completed = n == state["limit"]
        reason = (
            "Completed" if completed else "Time up" if expired else "Finished early"
        )
        assessment = assess(state)
        voice = (
            voice_score(folder)
            if any(state["media"])
            else {"prediction": "unknown", "message": "No voice recording."}
        )
        vocab = (
            analyze_vocabulary(
                candidate_text=" ".join(state["answers"]), allow_ai=state["ai"]
            )
            if n
            else {}
        )
        counts = Counter(state["emotions"])
        emotion = counts.most_common(1)[0][0] if counts else "Unavailable"
        score = assessment["score"]
        lines = [
            "INTERVIEW PRACTICE REPORT",
            stamp,
            state["username"],
            state["mode"].title(),
            f"{reason} | {n}/{state['limit']} answered",
            "Practice score: " + (str(score) + "/100" if n else "Unscored"),
            "75% content + 25% reasoning and examples. Only submitted answers count.",
            "Local checks match patterns. AI reviews can make errors. Neither verifies ability.",
            "Job skills also in resume: " + ", ".join(state["focus"]["matched"]),
            "Job skills not detected in resume: "
            + ", ".join(state["focus"]["unmentioned"]),
        ]
        for i, row in enumerate(assessment["rows"], 1):
            lines.extend(
                [
                    "",
                    f"Q{i}. {row['question']}",
                    row["question_context"],
                    row["answer"],
                    f"{row['source']} | {row['score']}/100 | Content {row['content']} | Detail {row['detail']}",
                    row["feedback"],
                    "Review: " + row["reference"],
                    "Rubric: " + "; ".join(row["matched"] + row["missing"]),
                ]
            )
        lines += [
            "",
            "DELIVERY (unscored)",
            voice["message"],
            "Experimental voice model. Independent accuracy unknown.",
            "Facial expression labels: "
            + (str(dict(counts)) if counts else "Unavailable"),
            vocab.get("feedback", "No answers to analyze."),
            ", ".join(vocab.get("used_vocab", [])),
            vocab.get("llm_feedback", ""),
        ]
        if voice.get("prediction") in ("confident", "unconfident"):
            lines.append(
                f"Model probability for confident class: {voice['confident_prob']:.1%}"
            )
        report = "\n".join(lines)
        (folder / "interview_summary.txt").write_text(report, encoding="utf8")
        result = dict(
            status="success",
            date=stamp,
            root_summary_filepath=f"interviews/{folder.name}/interview_summary.txt",
            mode=state["mode"],
            limit=state["limit"],
            reason=reason,
            username=state["username"],
            focus=state["focus"],
            assessment=assessment,
            voice_confidence=voice,
            vocabulary=vocab,
            dominant_emotion=emotion,
            emotion_counts=dict(counts),
            evaluation_report=report,
        )
        result["mongodb_eval_id"] = archive(
            "evaluations",
            dict(
                **result,
                interview=folder.name,
                user_id=state["user_id"],
                interview_mode=state["mode"],
                full_report=report,
            ),
        )
        state["result"] = result
        save(folder, state)
        return result


@app.get("/api/history")
def history(user=Depends(get_current_user)):
    if not user:
        raise HTTPException(401, "Sign in to view account history.")
    cursor = (
        get_db()
        .db["evaluations"]
        .find(
            {"user_id": str(user["_id"])},
            {"_id": 0, "user_id": 0, "interview": 0, "full_report": 0},
        )
        .sort("created_at", -1)
        .limit(30)
    )
    return list(cursor)


@app.get("/api/capabilities")
def capabilities():
    import importlib.util
    import shutil

    return dict(
        ai=gemini_client is not None,
        model=bool(
            (ROOT / "model/audio_classification_final.pth").exists()
            and importlib.util.find_spec("torch")
        ),
        voice=bool(shutil.which("ffmpeg") and importlib.util.find_spec("whisper")),
        camera=bool(importlib.util.find_spec("deepface")),
    )
