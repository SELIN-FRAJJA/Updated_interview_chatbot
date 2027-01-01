# AI Interview Studio

This edition keeps the original FastAPI frontend, dark theme, upload panel, track selector, camera, recording buttons, reports and login screens. The original Flask application is preserved under legacy/ for reference. Start the FastAPI application at the top level.

## Updating the enhanced version

Stop the old server. To keep your environment, copy main.py, question_engine.py, resume_context.py, practice.py, static/app.js and static/index.html and static/style.css from the extracted folder into the matching locations in the previous enhanced version. Keep your existing .env and .venv. No dependencies were added. Start the server again and use Ctrl+F5 in the browser. Begin a new interview with your own file.

## How to check personalization

- Upload your own PDF or DOCX and choose Parse Resume & Choose Interview Mode. The demo always uses the bundled example. Each question shows its source and résumé subject. Try the same file on both tracks.
- Technical questions use implementations, metrics, tools, architecture and testing. Behavioral questions ask about decisions, teamwork, responsibility and outcomes tied to the work you listed. Technical and behavioral answers use separate evaluation criteria.
- The job description helps prioritize matching résumé entries. General DSA or algorithms coursework does not imply a particular search algorithm. If there is too little readable context, the interviewer asks for an example.
- To use generative questions, configure Gemini below and select Use Gemini for questions and feedback before starting. Without it, local rules combine parsed résumé details with answer cues. They are more limited than a live language model. The source of the question and the source of its evaluation can differ.
- resume_context.py extracts and ranks résumé evidence. question_engine.py handles every question, including typed and spoken follow-ups. practice.py scores submitted answers only.

## First run on Windows

1. Extract the ZIP to a new folder. Use 64-bit Python 3.11 or 3.12 and an internet connection for the first installation. Keep the model folder beside main.py.
2. Double-click **start_interview.bat**. This creates .venv, installs the full requirements, checks FFmpeg, loads your PyTorch classifier and downloads Whisper tiny and DeepFace emotion weights before starting the interview timer. Leave the console open. Downloads, installation and model initialization can take several minutes and several GB of disk space.
3. Open the localhost URL printed in the terminal if the browser does not open automatically. Use Edge or Chrome. Upload a PDF or DOCX or use **Use sample resume**. Leave Camera checked. Choose **Parse Resume & Choose Interview Mode**, select Technical or Behavioral, then grant camera access.
4. Choose **Start Recording Answer**, allow microphone access, speak and choose **Stop & Submit Answer**. Review the transcript under Conversation so far. Continue or select **Finish early**. This submits an active recording or typed draft. The results include your classifier output, facial expression counts, language feedback, transcript and answer review. Copy or download the report and open History.
5. To test all media quickly, choose one question before starting. This skips the introduction and scores the topic directly. **Run demo with sample resume** is a separate scripted test with no camera or recording. It always runs locally as a guest.
6. Stop with Ctrl+C. Run start_interview.bat again for future sessions.

If Windows cannot find Python, install 64-bit Python 3.11 with the Python launcher. For a manual start from the project folder in PowerShell or Command Prompt, use the commands below. If you already have a working .venv, skip the first command.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe media_setup.py
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Keep one worker. If a download fails, retry media_setup.py with internet access. FFmpeg on PATH takes priority. Otherwise imageio-ffmpeg supplies a binary inside the environment. The launcher uses a free local port. The manual command uses a fixed port, useful for retaining browser permissions across launches.

## Session options

- Quick check uses a 180-second deadline across the entire interview. Full interview uses 15 minutes and defaults to five questions. Pick 1–8 questions. The first question uses your résumé by default. Check Start with introduction for the original opening question in a multi-question interview. Limit individual recordings to five minutes and 25 MB. The browser attempts to submit the last answer two seconds before expiry. Submit earlier on a slow connection. In-flight processing may finish after time runs out.
- The job description is optional. Technical practice uses skill matches, project questions and engineering fundamentals. Behavioral practice uses situational questions and STAR criteria. Local matching uses English keyword patterns and can miss paraphrases or contradictions.
- With Gemini enabled, the application can send résumé excerpts, job description, earlier questions and answers to Gemini for personalized questions, review and language feedback. If a request fails or the response fails topic, format or repetition checks, the app labels the local fallback and gives the reason. Local and Gemini reviews can both make errors. Review the transcribed words before interpreting the score.
- Only submitted answers count. Content carries 75% and reasoning and examples carry 25%. The separate voice and expression estimates do not determine ability or emotional state. The original classifier uses 40 averaged MFCCs and assumes the class order confident, unconfident. The supplied weights were retained. There was no independent labeled validation set.
- For speech and camera issues, check the site permissions and close other applications using the devices. If no face is detected the UI reports Unavailable. The browser can still accept typed responses. Audio-only sessions work with Camera unchecked.

## Private settings and data

Copy .env.example to .env if you want cloud review or persistent accounts. Use fresh credentials. Do not share .env.

- GEMINI_API_KEY and GEMINI_MODEL enable the Gemini checkbox. Select a model supported by your account. Leave unchecked for local processing.
- Set MONGO_URI to your running database, for example mongodb://localhost:27017/ for a local server. Set DATABASE_NAME to the existing FastAPI database if desired. Generate a fresh SECRET_KEY with python -c "import secrets; print(secrets.token_urlsafe(48))" to retain logins after restarts. Restart after changes. Blank MONGO_URI enables guest practice. Legacy Flask accounts are not migrated.
- Guests see up to 15 reports in the current tab. Accounts use the latest 30 reports linked to the account ID. Older reports without ownership IDs are excluded. The server stores parsed résumés, answers, audio and reports in interviews/ until manually removed. Camera images are processed in memory. MongoDB can store résumés and evaluations separately. This build is intended for localhost use.

## Checks

Run .venv\Scripts\python.exe -m pip install -r requirements-test.txt and then .venv\Scripts\python.exe -m pytest -q. Tests use temporary data, with test doubles for external services. For a labeled voice evaluation, place independent WAV recordings under heldout/confident and heldout/unconfident. Run .venv\Scripts\python.exe validate_voice.py heldout for accuracy, macro F1 and confusion matrix. A successful model load does not establish predictive accuracy.
