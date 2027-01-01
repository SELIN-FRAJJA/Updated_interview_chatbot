import os

os.environ.update(MONGO_URI="", GEMINI_API_KEY="")
import subprocess
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import docx
import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA", tmp_path)
    monkeypatch.setattr(
        main,
        "voice_score",
        lambda folder: {"prediction": "unknown", "message": "Unavailable"},
    )
    return TestClient(main.app)


def start(client, mode="technical"):
    stream = BytesIO()
    doc = docx.Document()
    doc.add_paragraph("Projects: Python C++ and SQL")
    doc.save(stream)
    response = client.post(
        "/api/upload-resume",
        files={"file": ("cv.docx", stream.getvalue())},
        data={"interview_mode": mode, "question_limit": 5},
    )
    assert response.status_code == 200, response.text
    return {"X-Interview-ID": response.json()["interview_id"]}


def test_pdf(client):
    out = client.post(
        "/api/upload-resume",
        files={"file": ("cv.pdf", Path("sample_resume.pdf").read_bytes())},
    )
    assert out.status_code == 200 and out.json()["analysis"]["word_count"] > 0


def test_invalid_resume(client):
    assert (
        client.post(
            "/api/upload-resume", files={"file": ("cv.doc", b"bad")}
        ).status_code
        == 400
    )


def test_guest_only(client):
    assert (
        client.post(
            "/api/login", json={"username": "test", "password": "x"}
        ).status_code
        == 503
    )
    assert (
        client.post(
            "/api/register",
            json={"username": "test", "email": "x@example.com", "password": "x"},
        ).status_code
        == 503
    )
    assert client.get("/api/db-status").json() == {"is_connected": False}


def test_invalid_token(client):
    assert (
        client.post(
            "/api/upload-resume",
            headers={"Authorization": "Bearer broken"},
            files={"file": ("cv.pdf", b"fake")},
        ).status_code
        == 401
    )


def test_invalid_audio(client):
    h = start(client)
    assert (
        client.post(
            "/api/upload-audio",
            headers=h,
            files={"audio": b"bad"},
            data={"question_count": 1},
        ).status_code
        == 400
    )
    assert client.post("/api/evaluate-interview", headers=h).status_code == 409


def test_silence(monkeypatch):
    monkeypatch.setattr(
        main,
        "speech_model",
        lambda: SimpleNamespace(transcribe=lambda p: {"text": " "}),
    )
    with pytest.raises(main.HTTPException) as e:
        main.transcribe("example.wav")
    assert e.value.status_code == 422


@pytest.mark.parametrize("mode", ["technical", "behavioral"])
def test_full_interview(client, mode, monkeypatch):
    a, b = start(client, mode), start(client)
    assert a != b
    audio = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=0.3",
            "-f",
            "webm",
            "pipe:1",
        ]
    )

    def answer(path):
        assert path.read_bytes()[:4] == b"RIFF"
        return "I built a Python solution with collaboration."

    monkeypatch.setattr(main, "transcribe", answer)
    for n in range(1, 6):
        result = client.post(
            "/api/upload-audio",
            headers=a,
            files={"audio": audio},
            data={"question_count": n},
        )
        assert result.status_code == 200, result.text
        assert result.json()["is_completed"] == (n == 5)
        if n < 5:
            assert result.json()["next_question"]["phase"].lower() == mode
    assert client.post("/api/evaluate-interview", headers=b).status_code == 409
    report = client.post("/api/evaluate-interview", headers=a).json()
    assert len(report["assessment"]["rows"]) == 5
    assert report["vocabulary"]["total_words"] == 35
    assert report == client.post("/api/evaluate-interview", headers=a).json()


def test_account_identity(client, monkeypatch):
    import database

    class Users:
        def insert_one(self, doc):
            self.user = doc

        def find_one(self, query):
            return (
                dict(self.user, _id=1)
                if query["username"] == self.user["username"]
                else None
            )

    users = Users()
    monkeypatch.setattr(database.db, "users_collection", users)
    monkeypatch.setattr(database.db, "is_connected", True)
    monkeypatch.setattr(main, "archive", lambda *args: None)
    login = {"username": "candidate", "password": "examplepass"}
    assert (
        client.post(
            "/api/register", json=dict(**login, email="test@example.com")
        ).status_code
        == 200
    )
    assert (
        client.post("/api/login", json=dict(login, password="wrong")).status_code == 401
    )
    token = client.post("/api/login", json=login).json()["access_token"]
    res = client.post(
        "/api/upload-resume",
        files={"file": ("cv.pdf", Path("sample_resume.pdf").read_bytes())},
        data={"username": "other"},
        headers={"Authorization": "Bearer " + token},
    )
    folder, _ = main.session(res.json()["interview_id"])
    assert main.load(folder)["username"] == "candidate"


def quick(client, **options):
    r = client.post("/api/upload-resume", data={"sample": "true", **options})
    assert r.status_code == 200, r.text
    return r.json(), {"X-Interview-ID": r.json()["interview_id"]}


def typed(client, h, n, text):
    return client.post(
        "/api/answer", headers=h, json={"question_count": n, "text": text}
    )


def test_early_and_replay(client):
    d, h = quick(client, job_description="Binary search and SQL")
    assert d["seconds"] == 180
    assert "binary search" not in d["first_question"]["question"].lower()
    assert typed(client, h, 2, "out of order").status_code == 409
    assert typed(client, h, 1, "   ").status_code == 422
    out = typed(client, h, 1, "I used the wrong strategy.")
    assert out.json()["next_question"]["question"] != d["first_question"]["question"]
    assert typed(client, h, 1, "duplicate").status_code == 409
    result = client.post("/api/evaluate-interview?finish=true", headers=h).json()
    assert (
        result["reason"] == "Finished early" and len(result["assessment"]["rows"]) == 1
    )
    assert typed(client, h, 2, "late").status_code == 409


def test_timeout(client, monkeypatch):
    d, h = quick(client)
    monkeypatch.setattr(main, "time", SimpleNamespace(time=lambda: d["deadline"]))
    assert typed(client, h, 1, "too late").status_code == 409
    result = client.post("/api/evaluate-interview", headers=h).json()
    assert result["reason"] == "Time up" and result["assessment"]["score"] is None


def test_content_matters(client):
    def score(text):
        d, h = upload_cv(client, "Skills: Binary search", question_limit=1)
        assert typed(client, h, 1, text).json()["is_completed"]
        return client.post("/api/evaluate-interview", headers=h).json()["assessment"]

    bad = score("Binary search works on unsorted data in linear time.")
    good = score(
        "For example on sorted input we compare the middle and discard half, so it takes O(log n)."
    )
    assert bad["rows"][0]["conflict"] and good["score"] == 100 and bad["score"] < 40


@pytest.mark.parametrize("mode", ["behavioral", "technical"])
def test_longest_plan(client, mode):
    d, h = quick(client, interview_mode=mode, question_limit=8)
    questions = [d["first_question"]["question"]]
    for i in range(1, 9):
        r = typed(
            client, h, i, "I led the project because I wanted to improve it."
        ).json()
        if r["next_question"]:
            questions.append(r["next_question"]["question"])
    assert len(set(questions)) == 8
    assert r["is_completed"]


def test_account_required_for_history(client):
    assert client.get("/api/history").status_code == 401


def test_ai_context_and_fallback(client, monkeypatch):
    import practice
    import question_engine

    prompts = []

    def simulated(prompt):
        prompts.append(prompt)
        return (
            "What happened after the first sprint?"
            if len(prompts) == 1
            else "malformed"
        )

    monkeypatch.setattr(main, "gemini_client", object())
    monkeypatch.setattr(question_engine, "_call_gemini", simulated)
    monkeypatch.setattr(practice, "_call_gemini", simulated)
    _, h = quick(
        client, interview_mode="behavioral", job_description="Teamwork", use_ai=True
    )
    typed(client, h, 1, "My first sprint had delays")
    typed(client, h, 2, "We moved our deadline")
    assert (
        "first sprint had delays" in prompts[2] and "moved our deadline" in prompts[2]
    )
    assert "Teamwork" in prompts[1]
    r = client.post("/api/evaluate-interview?finish=true", headers=h).json()
    assert r["assessment"]["rows"][0]["source"] == "Local rubric"


def test_voice_metrics():
    from validate_voice import metrics

    result = metrics([("confident", "confident"), ("unconfident", "confident")])
    assert result["accuracy"] == 0.5 and result["macro_f1"] == pytest.approx(1 / 3)
    with pytest.raises(ValueError):
        metrics([])


def test_valid_ai_review(monkeypatch, client):
    import practice
    import question_engine

    monkeypatch.setattr(main, "gemini_client", object())
    monkeypatch.setattr(
        practice,
        "_call_gemini",
        lambda prompt: (
            '[{"content":80,"detail":40,"feedback":"Illustrate the trade-off."}]'
        ),
    )
    monkeypatch.setattr(question_engine, "_call_gemini", lambda p: None)
    _, h = quick(client, question_limit=1, use_ai=True)
    typed(client, h, 1, "I would check the query plan.")
    r = client.post("/api/evaluate-interview", headers=h).json()
    assert r["assessment"]["score"] == 70
    assert r["assessment"]["rows"][0]["source"] == "Gemini"


def test_deadline_during_followup(client, monkeypatch):
    import question_engine

    monkeypatch.setattr(main, "gemini_client", object())
    d, h = quick(client, interview_mode="behavioral", use_ai=True)

    def slow(prompt):
        monkeypatch.setattr(
            main, "time", SimpleNamespace(time=lambda: d["deadline"] + 5)
        )
        return None

    monkeypatch.setattr(question_engine, "_call_gemini", slow)
    assert typed(client, h, 1, "I helped the team.").json()["is_completed"]
    r = client.post("/api/evaluate-interview", headers=h).json()
    assert r["reason"] == "Time up" and len(r["assessment"]["rows"]) == 1


def test_history_uses_user_id(client, monkeypatch):
    class Cursor:
        def find(self, query, projection):
            assert query == {"user_id": "123"}
            return self

        def sort(self, *args):
            return self

        def limit(self, n):
            return [{"mode": "technical"}][:n]

    monkeypatch.setattr(
        main, "get_db", lambda: SimpleNamespace(db={"evaluations": Cursor()})
    )
    main.app.dependency_overrides[main.get_current_user] = lambda: {"_id": "123"}
    try:
        assert client.get("/api/history").json() == [{"mode": "technical"}]
    finally:
        main.app.dependency_overrides.clear()


def test_original_intro_and_duration(client):
    data, h = quick(client, introduction=True, full_length=True, question_limit=5)
    assert data["seconds"] == 900
    assert data["first_question"]["question"].startswith("Tell me about yourself")
    out = typed(client, h, 1, "I built a service with Python.")
    assert out.json()["next_question"]["id"] == 2
    result = client.post("/api/evaluate-interview?finish=true", headers=h).json()
    assert result["assessment"]["rows"][0]["topic"] == "Introduction"
    assert result["limit"] == 5


def test_media_result_and_download(client, monkeypatch):
    import base64
    import sys

    cv2 = pytest.importorskip("cv2")
    import numpy as np

    d, h = quick(client, question_limit=1, introduction=True)
    assert d["seconds"] == 180
    mock = SimpleNamespace(analyze=lambda *a, **kw: [{"dominant_emotion": "neutral"}])
    monkeypatch.setitem(sys.modules, "deepface", SimpleNamespace(DeepFace=mock))
    buf = cv2.imencode(".jpg", np.zeros((100, 100, 3), np.uint8))[1]
    frame = "data:image/jpeg;base64," + base64.b64encode(buf).decode()
    assert (
        client.post("/api/analyze-frame", headers=h, json={"frame": frame}).json()[
            "emotion"
        ]
        == "Neutral"
    )
    typed(client, h, 1, "I implemented a test.")
    result = client.post("/api/evaluate-interview", headers=h).json()
    assert result["emotion_counts"] == {"Neutral": 1}
    assert (main.session(h["X-Interview-ID"])[0] / "interview_summary.txt").read_text(
        encoding="utf8"
    ) == result["evaluation_report"]


def upload_cv(client, text, **data):
    stream = BytesIO()
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    d.save(stream)
    r = client.post(
        "/api/upload-resume",
        files={"file": ("mine.docx", stream.getvalue())},
        data=data,
    )
    assert r.status_code == 200, r.text
    return r.json(), {"X-Interview-ID": r.json()["interview_id"]}


CV1 = """TECHNICAL SKILLS
Data Structures and Algorithms, DSA, Python
PROJECTS
ChronoVision | Search with CLIP, FAISS
Built a semantic video retrieval pipeline with embeddings.
"""
CV2 = """SKILLS
C++, DSA and Algorithms
INTERNSHIPS
Research Intern at NIT Trichy
Designed a portal for document uploads using MongoDB and React.
"""


@pytest.mark.parametrize("mode", ["technical", "behavioral"])
def test_resume_first_even_if_jd_unrelated(client, mode):
    for cv, name in [(CV1, "ChronoVision"), (CV2, "NIT Trichy")]:
        d, h = upload_cv(
            client,
            cv,
            interview_mode=mode,
            job_description="Binary search and DSA",
            question_limit=8,
        )
        q = d["first_question"]
        assert name in q["question"]
        assert q["source"] == "Local résumé rules"
        assert q["phase"].lower() == mode
        assert "Binary search" not in d["focus"]["resume"]
        asked = []
        for n in range(1, 9):
            assert "binary search" not in q["question"].lower()
            assert q["question"] not in asked
            asked.append(q["question"])
            q = typed(client, h, n, "I said binary search.").json()["next_question"]
        assert q is None
        result = client.post("/api/evaluate-interview", headers=h).json()
        assert name in result["assessment"]["rows"][0]["question_context"]


def test_followups_respond_to_different_answers(client):
    for mode, variants in [
        (
            "technical",
            [
                ("I cached the results with Redis.", "invalidate"),
                ("The query was slow.", "bottleneck"),
            ],
        ),
        (
            "behavioral",
            [
                ("We disagreed on scope.", "disagreement"),
                ("We had a tight deadline.", "time pressure"),
            ],
        ),
    ]:
        for answer, word in variants:
            _, h = upload_cv(client, CV1, interview_mode=mode)
            q = typed(client, h, 1, answer).json()["next_question"]
            assert word in q["question"] and "ChronoVision" in q["question"]


def test_jd_selects_overlapping_project_and_intro_can_redirect(client):
    cv = (
        CV1
        + "\nInternship Portal | MongoDB, React\nDeveloped an application for student uploads."
    )
    d, _ = upload_cv(client, cv, job_description="React and MongoDB")
    assert "Internship Portal" in d["first_question"]["question"]
    d, h = upload_cv(client, cv, introduction=True, job_description="React and MongoDB")
    assert d["first_question"]["source"] == "Optional introduction"
    assert (
        "ChronoVision"
        in typed(client, h, 1, "I built ChronoVision with FAISS.").json()[
            "next_question"
        ]["question"]
    )


def test_model_is_used_from_first_question_and_fallback_visible(client, monkeypatch):
    import question_engine

    calls = []
    good = "How did you measure the precision of ChronoVision on unseen video queries?"

    def model(prompt):
        calls.append(prompt)
        return good

    monkeypatch.setattr(main, "gemini_client", object())
    monkeypatch.setattr(question_engine, "_call_gemini", model)
    d, h = upload_cv(client, CV1, use_ai=True)
    q = d["first_question"]
    assert q["question"] == good and q["source"] == "Gemini"
    assert "ChronoVision" in calls[0] and "technical" in calls[0]
    second = typed(client, h, 1, "I tested ten clips").json()["next_question"]
    assert "ten clips" in calls[1] and second["source"] == "Local fallback"
    assert second["reason"] == "Repeated question" and second["question"] != good


def test_unrelated_ai_topic_and_wrong_track_rejected(client, monkeypatch):
    import question_engine

    monkeypatch.setattr(main, "gemini_client", object())
    for mode, text in [
        ("technical", "How would you implement binary search for ChronoVision?"),
        ("technical", "In ChronoVision how did you manage team conflict?"),
        ("behavioral", "How does FAISS indexing work in ChronoVision?"),
        ("behavioral", "How did you collaborate with the team at ExampleBank?"),
    ]:
        monkeypatch.setattr(question_engine, "_call_gemini", lambda p: text)
        d, _ = upload_cv(client, CV1, interview_mode=mode, use_ai=True)
        q = d["first_question"]
        assert q["source"] == "Local fallback" and "ChronoVision" in q["question"]
        assert q["question"] != text


def test_missing_context_asks_for_evidence(client):
    d, h = upload_cv(client, "A Candidate\ncandidate@example.com")
    assert d["first_question"]["source"] == "Limited résumé text"
    assert "Python" not in d["first_question"]["question"]
    assert (
        "Weather dashboard"
        in typed(client, h, 1, "Weather dashboard with Excel").json()["next_question"][
            "question"
        ]
    )


def test_late_pdf_evidence(client):
    import pymupdf

    with pymupdf.open() as pdf:
        for i in range(2):
            page = pdf.new_page()
            page.insert_textbox(
                (20, 20, 550, 800),
                "EDUCATION\n"
                + "Foundational studies in information technology.\n" * 39,
                fontsize=10,
            )
        page = pdf.new_page()
        page.insert_text(
            (32, 70),
            "PROJECTS\nRiverWatch | Water dashboard\nTech stack: Power BI\nBuilt a quality reporting dashboard.",
        )
        r = client.post("/api/upload-resume", files={"file": ("cv.pdf", pdf.tobytes())})
    assert r.status_code == 200
    assert "RiverWatch" in r.json()["first_question"]["question"]
    assert "Power BI" in r.json()["first_question"]["question"]


def test_behavioral_model_follows_own_track(client, monkeypatch):
    import question_engine

    monkeypatch.setattr(main, "gemini_client", object())

    def simulate(prompt):
        assert "behavioral" in prompt and "NIT Trichy" in prompt
        return (
            "How did you resolve a disagreement during your internship at NIT Trichy?"
        )

    monkeypatch.setattr(question_engine, "_call_gemini", simulate)
    d, _ = upload_cv(client, CV2, interview_mode="behavioral", use_ai=True)
    assert d["first_question"]["source"] == "Gemini"


def test_explicit_search_topic_only_once(client):
    d, h = upload_cv(client, "Skills: Binary search", question_limit=5)
    questions = [d["first_question"]["question"]]
    for n in range(1, 5):
        questions.append(
            typed(client, h, n, "I used binary search.").json()["next_question"][
                "question"
            ]
        )
    assert sum("binary search" in q.lower() for q in questions) == 1


def test_retrieval_grading(client):
    d, h = upload_cv(client, CV1, question_limit=1)
    assert "ranked result" in d["first_question"]["question"]
    typed(
        client,
        h,
        1,
        "I encoded the query with CLIP and ranked by cosine similarity. I compared to labeled results using recall.",
    )
    r = client.post("/api/evaluate-interview", headers=h).json()["assessment"]["rows"][
        0
    ]
    assert "query representation" in r["reference"] and r["content"] == 100


def test_job_only_cannot_inject_new_skill(client):
    d, h = upload_cv(
        client,
        CV2,
        job_description="Binary search, PostgreSQL, Redis",
        question_limit=3,
    )
    assert "NIT Trichy" in d["first_question"]["question"]
    assert not set(d["focus"]["job"]) & set(d["focus"]["resume"])
    q = typed(client, h, 1, "I tested document uploads.").json()["next_question"][
        "question"
    ]
    assert not any(
        word in q.lower() for word in ("binary search", "postgresql", "redis")
    )
