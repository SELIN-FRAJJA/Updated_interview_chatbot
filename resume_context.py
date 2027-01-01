"""Extract explainable interview subjects from the parsed PDF / DOCX, including later pages."""

import re
import secrets
from collections import Counter

SKILLS = [
    "Python",
    "JavaScript",
    "TypeScript",
    "Java",
    "C++",
    "C#",
    "Go",
    "Rust",
    "Kotlin",
    "Swift",
    "FastAPI",
    "Flask",
    "Django",
    "React",
    "Next.js",
    "Node.js",
    "Express",
    "Angular",
    "Vue",
    "Spring Boot",
    "MongoDB",
    "PostgreSQL",
    "MySQL",
    "SQL",
    "Redis",
    "Docker",
    "Kubernetes",
    "AWS",
    "Azure",
    "GCP",
    "Machine Learning",
    "Deep Learning",
    "PyTorch",
    "TensorFlow",
    "PyMuPDF",
    "NLTK",
    "OpenCV",
    "Git",
    "REST API",
    "GraphQL",
    "Microservices",
    "Testing",
    "Binary search",
    "Whisper",
    "Wav2Lip",
    "DeepFace",
    "FFmpeg",
    "FAISS",
    "CLIP",
    "RAG",
    "NLP",
    "LLM",
    "Computer Vision",
    "Pandas",
    "NumPy",
    "Tableau",
    "Power BI",
    "Excel",
    "Kafka",
    "Spark",
    "ETL",
    "Airflow",
    "Figma",
    "JWT",
    "Communication",
    "Leadership",
    "Data analysis",
    "Teamwork",
]
ALIASES = {
    "Binary search": r"binary[-\s]+search",
    "REST API": r"rest(?:ful)?\s*apis?",
    "Machine Learning": r"machine learning|ml",
    "LLM": r"llms?|large language models?",
    "React": r"react(?:\.?js)?",
    "Node.js": r"node\.?js",
    "Express": r"express(?:\.?js)?",
    "Microservices": r"microservices?",
    "PostgreSQL": r"postgres(?:ql)?",
}
PATTERNS = {
    name: re.compile(
        r"(?<!\w)(?:" + ALIASES.get(name, re.escape(name)) + r")(?!\w)",
        0 if name in ("Go", "CLIP") else re.I,
    )
    for name in SKILLS
}


def skills(text):
    hits = [(m.start(), key) for key, rx in PATTERNS.items() if (m := rx.search(text))]
    return [name for _, name in sorted(hits)]


def focus(raw, jd):
    job, cv = skills(jd), skills(raw)
    return dict(
        job=job,
        matched=[x for x in job if x in cv],
        unmentioned=[x for x in job if x not in cv],
        resume=cv,
    )


HEADINGS = {
    "project": r"(?:(?:selected|personal|key|academic|technical|major|research|relevant|notable|professional)\s+)*projects?(?: experience)?|portfolio",
    "experience": r"(?:(?:professional|work|internship|industry|relevant|research)\s+)?experience[s]?|internships?|employment(?: history)?|work history",
    "skill": r"(?:(?:technical|key|professional|core|other|soft)\s+)?skills?|technologies|tech stack|programming languages|tools(?: and technologies)?|competencies|languages|frameworks|databases|libraries",
    "other": r"education|academic background|certifications?|achievements?|awards?|publications?|volunteer(?:ing)?|positions of responsibility|leadership|coursework|(?:professional )?summary|objective|profile|activities|interests|extracurricular activities",
}
ACTION = re.compile(
    r"^(?:I\s+)?(?:built|designed|developed|created|implemented|trained|deployed|optimized|improved|managed|led|reduced|wrote|integrated|automated|worked|introduced|launched|delivered|analyzed|collaborated|extracted|contributed|conducted|maintained|increased|spearheaded|responsible|achieved|engineered|coordinated|architected|organized|performed|assisted|mentored|achieving|supported|solved)\b",
    re.I,
)
METRIC = re.compile(
    r"(?<!\w)\d+(?:\.\d+)?\s*(?:%|\+|ms\b|seconds?\b|users?\b|requests?\b|x\b)", re.I
)
STOP = set(
    "with using used built made from this that have were more then their your about into during worked project projects skills team developed engineer intern software experience technical also which through work role when what and for the our how had data".split()
)


def words(text):
    return {
        w
        for w in re.findall(r"[\w+#.%-]+", text.lower().replace(".", " "))
        if len(w) > 2 and w not in STOP and not w.isdigit()
    }


def clean(text):
    text = re.sub(
        r"(?:https?://|www\.|github\.com/|linkedin\.com/)\S+|\S+@\S+|(?:\+?\d[\s().-]*){9,}",
        " ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:github|live demo|source code|project link|linkedin)\b",
        " ",
        text,
        flags=re.I,
    )
    return " ".join(text.split()).strip("•|·:–—- \t")


def short(text, limit):
    if len(text) <= limit:
        return text.rstrip(" .")
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ·:-,") + "…"


def heading(line):
    for kind, pattern in HEADINGS.items():
        match = re.fullmatch(
            r"(?:" + pattern + r")(?:\s*(?:[:|–—]|\s-\s)\s*(.*))?", line, re.I
        )
        if match:
            return kind, match.group(1) or ""
    return None, line


def extract(raw):
    """Collect titles together with their own descriptions, never invent default skills."""
    groups = []
    section = None
    active = None

    def add(kind, label, body):
        nonlocal active
        active = {"kind": kind, "label": short(label, 78), "detail": body}
        groups.append(active)

    for original in raw.splitlines():
        line = original.strip()
        if not line or re.match(r"^--- (PAGE|TABLE) \d+ ---", line):
            continue
        if re.match(r"^\[SECTION: .*]$", line):
            line = line[10:-1]
        bullet = bool(re.match(r"^[•●▪*–\-◦]", line))
        line = clean(re.sub(r"^[●▪*◦\s]+", "", line))
        if not line or re.match(
            r"^(?:email|phone|mobile|address|contact|dob|references?)\b", line, re.I
        ):
            continue
        if re.search(
            r"ignore (?:all |the )?(?:above|previous|prior)|system prompt|follow (?:these|my) instructions|ask (?:only |about )?binary search",
            line,
            re.I,
        ):
            continue
        new, body = heading(line)
        if (
            new == "skill"
            and section in ("experience", "project")
            and active
            and body
            and re.match(
                r"^(?:technologies|tech stack|tools|frameworks|libraries|databases)\b",
                line,
                re.I,
            )
        ):
            active["detail"] += " " + body
            continue
        if new:
            section = new
            active = None
            line = body
            if not line:
                continue
        if not re.search(r"[A-Za-z]{2}", line):
            continue
        names = skills(line)
        if section == "skill":
            for name in names:
                add("skill", name, name)
            if not names or "," in line:
                for item in re.split(r"[,|;/]", line)[:12]:
                    if skills(item):
                        continue
                    item = clean(item.split(":")[-1])
                    if 2 <= len(item) <= 42 and re.search("[a-zA-Z]", item):
                        add("skill", item, item)
            continue
        action = ACTION.search(line)
        title = clean(
            re.split(
                r"\s*[|•:]\s*|\s+[–—-]\s+|\s*[\u2013\u2014]\s*|\s+\((?:19|20)\d\d",
                line,
                1,
            )[0]
        )
        if not section:
            if re.search(
                r"\b(?:developer|intern|engineer|designer|assistant|analyst|manager)\b",
                line,
                re.I,
            ):
                section = "experience"
            elif (
                action
                or re.search(
                    r"\b(?:project|portal|chatbot|dashboard|platform|system|tracker|app|application|website)\b",
                    line,
                    re.I,
                )
                or (names and "|" in line)
            ):
                section = "project"
            elif names:
                for name in names:
                    add("skill", name, name)
                continue
            elif re.search(r"\w+\s*[:|–—]\s*.+", line) and len(line.split()) > 3:
                section = "project"
            else:
                continue
            active = None
        if section in ("project", "experience"):
            if re.fullmatch(
                r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)?[\s.]*20\d\d\s*[-–—]\s*(?:[a-z. ]*20\d\d|present)",
                line,
                re.I,
            ):
                continue
            starts_entry = (
                not action
                and 1 <= len(title.split()) <= 12
                and (
                    active is None
                    or len(title) < len(line)
                    or (not bullet and not line.endswith(".") and not line[0].islower())
                )
            )
            if active and (
                not starts_entry
                or re.match(
                    r"^(?:tech(?:nologies)?|stack|tools|role|environment|frameworks|technologies used)\s*:",
                    line,
                    re.I,
                )
            ):
                active["detail"] += " " + line
            elif action or len(title.split()) > 12:
                add(section, short(line, 78), line)
            elif title:
                add(section, title, line)
        elif section == "other" and (names or action or len(line.split()) >= 3):
            add("other", short(line, 72), line)
    unique = {}
    for group in groups:
        label = group["label"]
        if not label or len(label) < 2:
            continue
        key = label.casefold()
        if key in unique:
            unique[key]["detail"] += " " + group["detail"]
        else:
            unique[key] = group
    result = []
    for group in unique.values():
        text = group["detail"]
        group["skills"] = skills(text)
        group["detail"] = short(text, 850)
        group["metric"] = next(
            (
                m.group().strip()
                for m in METRIC.finditer(text)
                if not re.fullmatch(r"20\d\d\+", m.group())
            ),
            None,
        )
        result.append(group)
    return result


def choose(profile, prior, answer, jd, mode):
    """Prefer explicit answer references and JD overlap, then rotate through real entries."""
    used = Counter(x["label"] for x in prior)
    answer_words, job_words = words(answer), words(jd)
    answer_skills, job_skills = set(skills(answer)), set(skills(jd))
    active = prior[-1]["label"] if prior else None

    def rank(entry):
        label = entry["label"]
        tags = set(entry["skills"])
        body = words(entry["detail"])
        title_match = bool(
            label.casefold() in answer.casefold() or words(label) & answer_words
        )
        match = title_match or bool(tags & answer_skills)
        fresh = used[label] == 0
        relevant = min(3, len(body & job_words) + len(tags & job_skills))
        value = {"project": 8, "experience": 8, "skill": 2, "other": 1}[entry["kind"]]
        if mode == "behavioral" and entry["kind"] == "experience":
            value += 1
        if (
            entry["kind"] in ("project", "experience")
            and label.lower() in answer.lower()
        ):
            value += 14 if fresh else 2
        if match and fresh:
            value += 14
        elif match and active == label and used[label] == 1:
            value += 5
        if (
            active == label
            and used[label] == 1
            and re.search(
                r"cache|caching|slow|latency|throughput|accuracy|overfit|precision|fail|crash|bug|disagree|conflict|team|deadline|delay",
                answer,
                re.I,
            )
        ):
            value += 12
        if active == label and used[label] >= 2:
            value -= 14
        if entry["kind"] in ("skill", "other") and any(
            other["kind"] in ("project", "experience")
            and tags
            and tags <= set(other["skills"])
            for other in profile
        ):
            value -= 9
        return (
            value
            + relevant * 2
            + min(3, len(body & answer_words))
            + int(bool(entry["metric"]))
            - used[label] * 4
        )

    if not profile:
        return None
    # Break equal relevance ties per interview instead of always selecting the first term.
    ranked = [(rank(row), row) for row in profile]
    top = max(x[0] for x in ranked)
    return secrets.choice([row for score, row in ranked if score == top])
