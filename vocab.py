import os
from nltk.tokenize import wordpunct_tokenize
from textblob import TextBlob

PROFESSIONAL_VOCAB = {
    "self-introduction",
    "background",
    "experience",
    "skills",
    "strengths",
    "abilities",
    "competencies",
    "qualities",
    "weaknesses",
    "challenges",
    "growth areas",
    "self-awareness",
    "future goals",
    "aspirations",
    "vision",
    "career path",
    "professional development",
    "qualifications",
    "role",
    "value",
    "contribution",
    "leadership",
    "collaboration",
    "optimization",
    "solution",
    "architecture",
    "implementation",
    "deliverable",
}


def analyze_vocabulary(
    transcription_folder="transcriptions", candidate_text=None, allow_ai=True
) -> dict:
    """
    Analyzes candidate transcription text for lexical diversity, vocabulary size,
    sentiment, and professional vocabulary usage.
    """
    combined_transcript = candidate_text or ""

    if not combined_transcript and os.path.exists(transcription_folder):
        for filename in os.listdir(transcription_folder):
            if filename.endswith(".txt"):
                file_path = os.path.join(transcription_folder, filename)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        combined_transcript += f.read() + " "
                except Exception:
                    pass

    combined_transcript = combined_transcript.strip()

    if not combined_transcript:
        return {
            "total_words": 0,
            "vocab_size": 0,
            "lexical_diversity": 0.0,
            "sentiment": "Neutral",
            "sentiment_score": 0.0,
            "used_vocab": [],
            "missed_vocab": list(PROFESSIONAL_VOCAB)[:10],
            "feedback": "No transcription data recorded.",
            "llm_feedback": "",
        }

    try:
        # Step 1: Tokenize
        tokens = wordpunct_tokenize(combined_transcript.lower())
        filtered_words = [w for w in tokens if w.isalnum()]

        total_words = len(filtered_words)
        unique_words = set(filtered_words)
        vocab_size = len(unique_words)
        lexical_diversity = (
            round(vocab_size / total_words, 2) if total_words > 0 else 0.0
        )

        # Step 2: Vocabulary Match
        used_vocab = sorted(
            list(
                w
                for w in PROFESSIONAL_VOCAB
                if f" {w} " in f" {combined_transcript.lower()} " or w in unique_words
            )
        )
        missed_vocab = sorted(list(PROFESSIONAL_VOCAB - set(used_vocab)))

        # Step 3: Sentiment Analysis via TextBlob
        blob = TextBlob(combined_transcript)
        sentiment_score = round(blob.sentiment.polarity, 2)
        if sentiment_score > 0.1:
            sentiment = "Positive"
        elif sentiment_score < -0.1:
            sentiment = "Negative"
        else:
            sentiment = "Neutral"

        feedback_msg = (
            f"Analyzed {total_words} words. Lexical diversity score: {lexical_diversity}. "
            f"Overall response sentiment is {sentiment}. "
            f"Used {len(used_vocab)} professional keywords."
        )

        # Step 4: LLM-generated improvement feedback
        vocab_result = {
            "total_words": total_words,
            "vocab_size": vocab_size,
            "lexical_diversity": lexical_diversity,
            "sentiment": sentiment,
            "sentiment_score": sentiment_score,
            "used_vocab": used_vocab,
            "missed_vocab": missed_vocab[:8],
        }
        llm_feedback = generate_llm_vocabulary_feedback(
            vocab_result, combined_transcript, allow_ai
        )

        return {
            "total_words": total_words,
            "vocab_size": vocab_size,
            "lexical_diversity": lexical_diversity,
            "sentiment": sentiment,
            "sentiment_score": sentiment_score,
            "used_vocab": used_vocab,
            "missed_vocab": missed_vocab[:8],
            "feedback": feedback_msg,
            "llm_feedback": llm_feedback,
        }

    except Exception:
        return {
            "total_words": 0,
            "vocab_size": 0,
            "lexical_diversity": 0.0,
            "sentiment": "Neutral",
            "sentiment_score": 0.0,
            "used_vocab": [],
            "missed_vocab": [],
            "error": "unavailable",
            "feedback": "Vocabulary analysis unavailable.",
            "llm_feedback": "",
        }


def generate_llm_vocabulary_feedback(
    vocab_result: dict, transcript_sample: str = "", allow_ai=True
) -> str:
    """
    Calls the Gemini API to generate a personalized, actionable vocabulary
    improvement plan based on the candidate's interview metrics.

    Falls back to a structured static message if the API is unavailable.
    """
    try:
        if not allow_ai:
            raise ValueError("Local tips")
        from google import genai

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("No GEMINI_API_KEY set.")

        client = genai.Client(api_key=api_key, http_options={"timeout": 12000})

        total_words = vocab_result.get("total_words", 0)
        lexical_div = vocab_result.get("lexical_diversity", 0.0)
        sentiment = vocab_result.get("sentiment", "Neutral")
        sentiment_score = vocab_result.get("sentiment_score", 0.0)
        used_vocab = vocab_result.get("used_vocab", [])
        missed_vocab = vocab_result.get("missed_vocab", [])

        # Truncate transcript sample to avoid excessive token usage
        sample_text = (
            (transcript_sample[:800] + "...")
            if len(transcript_sample) > 800
            else transcript_sample
        )

        prompt = f"""You are an expert interview coach evaluating a candidate's spoken language during a job interview.

Based on the following vocabulary and language metrics, provide a clear, concise, and actionable improvement plan.

--- CANDIDATE METRICS ---
Total Words Spoken   : {total_words}
Lexical Diversity    : {lexical_div} (scale 0–1; higher = richer vocabulary)
Response Sentiment   : {sentiment} (polarity score: {sentiment_score})
Professional Words Used   : {", ".join(used_vocab) if used_vocab else "None"}
Professional Words Missed : {", ".join(missed_vocab) if missed_vocab else "None"}
Transcript Sample    : "{sample_text}"

--- INSTRUCTIONS ---
Write a structured feedback report with exactly these three sections:
1. ✅ STRENGTHS — What the candidate did well linguistically (2–3 bullet points)
2. ⚠️ AREAS TO IMPROVE — Specific weaknesses observed (2–3 bullet points)  
3. 🎯 ACTION PLAN — Concrete, practical steps to improve for next interview (3–4 bullet points, include example phrases or vocabulary they could use)

Keep it professional, direct, and encouraging. Total length: 150–200 words."""

        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL") or "gemini-2.5-flash", contents=prompt
        )
        return response.text.strip()

    except Exception:
        print("[VocabLLM] Gemini feedback unavailable, using local tips")
        # Structured static fallback
        lex = vocab_result.get("lexical_diversity", 0.0)
        used = vocab_result.get("used_vocab", [])
        missed = vocab_result.get("missed_vocab", [])
        sentiment = vocab_result.get("sentiment", "Neutral")

        strengths = []
        improvements = []

        if lex >= 0.8:
            strengths.append(
                "Excellent lexical diversity — rich and varied vocabulary."
            )
        elif lex >= 0.6:
            strengths.append("Good vocabulary range with reasonable diversity.")
        else:
            improvements.append(
                "Expand your vocabulary — avoid repeating the same words."
            )

        if sentiment == "Positive":
            strengths.append(
                "Positive tone — comes across as enthusiastic and motivated."
            )
        elif sentiment == "Negative":
            improvements.append(
                "Tone came across as negative — frame challenges as learning opportunities."
            )

        if used:
            strengths.append(
                f"Used {len(used)} professional interview keywords: {', '.join(used)}."
            )
        if missed:
            improvements.append(f"Consider incorporating: {', '.join(missed[:5])}.")

        fallback = "Local practice tips\n✅ STRENGTHS\n"
        fallback += (
            "\n".join(f"  • {s}" for s in strengths)
            if strengths
            else "  • Responses were recorded successfully.\n"
        )
        fallback += "\n\n⚠️ AREAS TO IMPROVE\n"
        fallback += (
            "\n".join(f"  • {i}" for i in improvements)
            if improvements
            else "  • Continue practicing structured STAR-method responses.\n"
        )
        fallback += "\n\n🎯 ACTION PLAN\n"
        fallback += "  • Practice the STAR method (Situation, Task, Action, Result) for every answer.\n"
        fallback += "  • Use transition phrases like 'To elaborate...', 'Building on that...', 'The key outcome was...'.\n"
        fallback += "  • Record yourself answering common questions and review your word choices.\n"
        return fallback


if __name__ == "__main__":
    result = analyze_vocabulary("transcriptions")
    print("Test Vocab Analysis:", result)
    if result.get("llm_feedback"):
        print("\n--- LLM Feedback ---\n", result["llm_feedback"])
