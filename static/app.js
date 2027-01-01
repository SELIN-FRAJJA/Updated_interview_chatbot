document.addEventListener('DOMContentLoaded', () => {
    // -----------------------------------------------------------------------
    // State
    // -----------------------------------------------------------------------
    let currentUser = localStorage.getItem('username') || "Guest_User";
    let authToken   = localStorage.getItem('token')    || null;
    let selectedFile     = null;
    let selectedMode     = null;          // 'technical' | 'behavioral'

    let interviewQuestions = [];          // [{id, phase, question}, ...]
    let currentQuestionIdx = 0;           // 0-based pointer into interviewQuestions
    let interviewId = null;
    let framePending = false;
    function interviewPost(url, options) {
        return fetch(url, {...options, headers: {...options.headers, 'X-Interview-ID': interviewId}});
    }
    let currentReportContent = "";

    let mediaRecorder  = null;
    let audioChunks    = [];
    let webcamStream   = null;
    let emotionInterval = null;

    // -----------------------------------------------------------------------
    // DOM — Auth
    // -----------------------------------------------------------------------
    const mongoStatusBadge = document.getElementById('mongoStatusBadge');
    const openAuthBtn      = document.getElementById('openAuthBtn');
    const authModal        = document.getElementById('authModal');
    const closeAuthModal   = document.getElementById('closeAuthModal');
    const tabLoginBtn      = document.getElementById('tabLoginBtn');
    const tabRegisterBtn   = document.getElementById('tabRegisterBtn');
    const loginForm        = document.getElementById('loginForm');
    const registerForm     = document.getElementById('registerForm');
    const loginAlert       = document.getElementById('loginAlert');
    const regAlert         = document.getElementById('regAlert');
    const userProfile      = document.getElementById('userProfile');
    const userDisplayName  = document.getElementById('userDisplayName');
    const logoutBtn        = document.getElementById('logoutBtn');

    // DOM — Steppers & cards
    const step1 = document.getElementById('stepIndicator1');
    const step2 = document.getElementById('stepIndicator2');
    const step3 = document.getElementById('stepIndicator3');
    const step4 = document.getElementById('stepIndicator4');
    const step2Label = document.getElementById('step2Label');

    const resumeStepCard      = document.getElementById('resumeStepCard');
    const interviewStudioCard = document.getElementById('interviewStudioCard');
    const resultsSection      = document.getElementById('resultsSection');

    // DOM — Upload
    const dropZone         = document.getElementById('dropZone');
    const resumeFileInput  = document.getElementById('resumeFileInput');
    const browseFileBtn    = document.getElementById('browseFileBtn');
    const selectedFileInfo = document.getElementById('selectedFileInfo');
    const selectedFileName = document.getElementById('selectedFileName');
    const selectedFileSize = document.getElementById('selectedFileSize');
    const startInterviewBtn = document.getElementById('startInterviewBtn');

    // DOM — Mode Modal
    const modeModal          = document.getElementById('modeModal');
    const selectTechnicalBtn = document.getElementById('selectTechnicalBtn');
    const selectBehavioralBtn = document.getElementById('selectBehavioralBtn');

    // DOM — Studio
    const currentPhaseBadge  = document.getElementById('currentPhaseBadge');
    const questionCounter    = document.getElementById('questionCounter');
    const liveEmotionText    = document.getElementById('liveEmotionText');
    const webcamFeed         = document.getElementById('webcamFeed');
    const currentQuestionText = document.getElementById('currentQuestionText');
    const recordingStatusText = document.getElementById('recordingStatusText');
    const audioWaveVisual    = document.getElementById('audioWaveVisual');
    const startRecordBtn     = document.getElementById('startRecordBtn');
    const stopRecordBtn      = document.getElementById('stopRecordBtn');

    // DOM — Results
    const rootFilePath       = document.getElementById('rootFilePath');
    const evalConfidenceLabel = document.getElementById('evalConfidenceLabel');
    const evalConfidenceDetail = document.getElementById('evalConfidenceDetail');
    const evalEmotionLabel   = document.getElementById('evalEmotionLabel');
    const evalVocabLabel     = document.getElementById('evalVocabLabel');
    const evalVocabDetail    = document.getElementById('evalVocabDetail');
    const parsedTextPre      = document.getElementById('parsedTextPre');
    const copyTextBtn        = document.getElementById('copyTextBtn');
    const downloadTextBtn    = document.getElementById('downloadTextBtn');

    // -----------------------------------------------------------------------
    // Init
    // -----------------------------------------------------------------------
    const el=id=>document.getElementById(id);
    const write=(parent,tag,text)=>{
        const item=document.createElement(tag);
        item.textContent=text;
        parent.append(item);
        return item;
    };
    let TOTAL_QUESTIONS=3, end=0, timer, busy=false, closing=false, finished=false, demo=false, automaticStop, cameraRequest=0;
    let caps={};
    for(let n=1;n<=8;n++) el('limit').add(new Option(n+' question'+(n===1?'':'s'),n,n===3,n===3));
    el('duration').onchange=()=>el('limit').value=el('duration').value==='full'?'5':'3';
    el('sample').onclick=()=>handleFileSelected(Object.assign(new File([], 'sample_resume.pdf'),{isSample:true}));
    el('demo').onclick=()=>{selectedMode='technical';uploadResumeAndStart(true)};
    el('again').onclick=()=>location.reload();
    fetch('/api/capabilities').then(r=>r.json()).then(info=>{
        caps=info;
        el('ai').disabled=!info.ai;
        el('services').textContent=[
            info.voice?'Whisper installed':'Speech unavailable · check FFmpeg and Whisper',
            info.model?'Voice classifier found':'Voice classifier unavailable',
            info.camera?'DeepFace installed':'Camera analysis unavailable',
            info.ai?'Gemini available when selected':'Local résumé questions · add GEMINI_API_KEY to .env and restart to enable Gemini'
        ].join('  ·  ');
    }).catch(()=>el('services').textContent='Unable to check services.');
    checkDbStatus();
    updateUserUI();

    // -----------------------------------------------------------------------
    // DB Status
    // -----------------------------------------------------------------------
    async function checkDbStatus() {
        try {
            const res  = await fetch('/api/db-status');
            const data = await res.json();
            if (data.is_connected) {
                mongoStatusBadge.className = 'status-badge status-connected';
                mongoStatusBadge.innerHTML = '<i class="fa-solid fa-database"></i> <span>MongoDB: Connected</span>';
            } else {
                mongoStatusBadge.className = 'status-badge status-offline';
                mongoStatusBadge.innerHTML = '<i class="fa-solid fa-server"></i> <span>MongoDB: Local Mode</span>';
            }
        } catch {
            mongoStatusBadge.className = 'status-badge status-offline';
            mongoStatusBadge.innerHTML = '<i class="fa-solid fa-circle-exclamation"></i> <span>DB Offline</span>';
        }
    }

    // -----------------------------------------------------------------------
    // Auth UI helpers
    // -----------------------------------------------------------------------
    function updateUserUI() {
        if (authToken && currentUser) {
            userDisplayName.textContent = currentUser;
            userProfile.classList.remove('hidden');
            openAuthBtn.classList.add('hidden');
        } else {
            userProfile.classList.add('hidden');
            openAuthBtn.classList.remove('hidden');
        }
    }

    openAuthBtn.addEventListener('click', () => authModal.classList.remove('hidden'));
    closeAuthModal.addEventListener('click', () => authModal.classList.add('hidden'));

    tabLoginBtn.addEventListener('click', () => {
        tabLoginBtn.classList.add('active');   tabRegisterBtn.classList.remove('active');
        loginForm.classList.remove('hidden');  registerForm.classList.add('hidden');
    });
    tabRegisterBtn.addEventListener('click', () => {
        tabRegisterBtn.classList.add('active'); tabLoginBtn.classList.remove('active');
        registerForm.classList.remove('hidden'); loginForm.classList.add('hidden');
    });

    loginForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        loginAlert.classList.add('hidden');
        const username = document.getElementById('loginUsername').value;
        const password = document.getElementById('loginPassword').value;
        try {
            const res  = await fetch('/api/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, password })
            });
            const data = await res.json();
            if (res.ok) {
                authToken   = data.access_token;
                currentUser = data.username;
                localStorage.setItem('token',    authToken);
                localStorage.setItem('username', currentUser);
                updateUserUI();
                authModal.classList.add('hidden');
            } else {
                loginAlert.textContent = data.detail || 'Login failed.';
                loginAlert.classList.remove('hidden');
            }
        } catch {
            loginAlert.textContent = 'Server error during login.';
            loginAlert.classList.remove('hidden');
        }
    });

    registerForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        regAlert.classList.add('hidden');
        const username = document.getElementById('regUsername').value;
        const email    = document.getElementById('regEmail').value;
        const password = document.getElementById('regPassword').value;
        try {
            const res  = await fetch('/api/register', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, email, password })
            });
            const data = await res.json();
            if (res.ok) {
                authToken   = data.access_token;
                currentUser = data.username;
                localStorage.setItem('token',    authToken);
                localStorage.setItem('username', currentUser);
                updateUserUI();
                authModal.classList.add('hidden');
            } else {
                regAlert.textContent = data.detail || 'Registration failed.';
                regAlert.classList.remove('hidden');
            }
        } catch {
            regAlert.textContent = 'Server error during registration.';
            regAlert.classList.remove('hidden');
        }
    });

    logoutBtn.addEventListener('click', () => {
        authToken   = null;
        currentUser = "Guest_User";
        localStorage.removeItem('token');
        localStorage.removeItem('username');
        if (interviewId) window.location.reload();
        updateUserUI();
    });

    // -----------------------------------------------------------------------
    // File Selection
    // -----------------------------------------------------------------------
    browseFileBtn.addEventListener('click', () => resumeFileInput.click());
    dropZone.addEventListener('click', (e) => {
        if (e.target !== browseFileBtn && !browseFileBtn.contains(e.target)) {
            resumeFileInput.click();
        }
    });

    ['dragenter', 'dragover'].forEach(evt =>
        dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.add('dragover'); })
    );
    ['dragleave', 'drop'].forEach(evt =>
        dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.remove('dragover'); })
    );
    dropZone.addEventListener('drop', e => {
        if (e.dataTransfer.files.length > 0) handleFileSelected(e.dataTransfer.files[0]);
    });
    resumeFileInput.addEventListener('change', e => {
        if (e.target.files.length > 0) handleFileSelected(e.target.files[0]);
    });

    function handleFileSelected(file) {
        const validExts = ['.pdf', '.docx'];
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        if (!validExts.includes(ext)) {
            alert('Please select a valid PDF or DOCX document file.');
            return;
        }
        selectedFile = file;
        selectedFileName.textContent = file.name;
        selectedFileSize.textContent = `(${(file.size / 1024).toFixed(1)} KB)`;
        selectedFileInfo.classList.remove('hidden');
        el('demo').disabled=false; startInterviewBtn.disabled = false;
    }

    // -----------------------------------------------------------------------
    // Step 1 — Click "Parse Resume" → Show Mode Selection Modal
    // -----------------------------------------------------------------------
    startInterviewBtn.addEventListener('click', () => {
        if (!selectedFile) return;
        // Open the mode selection modal — don't upload yet
        modeModal.classList.remove('hidden');
    });

    // -----------------------------------------------------------------------
    // Mode Selection — Technical
    // -----------------------------------------------------------------------
    selectTechnicalBtn.addEventListener('click', () => {
        selectedMode = 'technical';
        modeModal.classList.add('hidden');
        uploadResumeAndStart();
    });

    // -----------------------------------------------------------------------
    // Mode Selection — Behavioral
    // -----------------------------------------------------------------------
    selectBehavioralBtn.addEventListener('click', () => {
        selectedMode = 'behavioral';
        modeModal.classList.add('hidden');
        uploadResumeAndStart();
    });

    // Prevent mode modal from closing by clicking the backdrop
    // (user must explicitly choose a track)
    modeModal.addEventListener('click', (e) => {
        if (e.target === modeModal) e.stopPropagation();
    });

    // -----------------------------------------------------------------------
    // Upload Resume & Initialise Interview
    // -----------------------------------------------------------------------
    async function uploadResumeAndStart(example=false) {
        if(el('demo').disabled)return;
        demo=example;
        el('demo').disabled=true;
        TOTAL_QUESTIONS=demo?3:Number(el('limit').value);
        startInterviewBtn.disabled = true;
        startInterviewBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Parsing Resume & Building Q1...';

        const formData = new FormData();
        if(demo||selectedFile.isSample) formData.set('sample','true');
        else formData.set('file',selectedFile);
        formData.set('job_description',demo?'PyMuPDF, MongoDB and FastAPI':el('job').value);
        formData.set('question_limit',TOTAL_QUESTIONS);
        formData.set('full_length',!demo&&el('duration').value==='full');
        formData.set('introduction',!demo&&el('intro').checked);
        formData.set('use_ai',!demo&&el('ai').checked);
        formData.append('username',       currentUser);
        formData.append('interview_mode', selectedMode);

        try {
            const res  = await fetch('/api/upload-resume', { headers: authToken && !demo ? {Authorization: 'Bearer ' + authToken} : {}, method: 'POST', body: formData });
            const data = await res.json();

            if (res.ok) {

                interviewId = data.interview_id;
                const q1 = data.first_question;
                interviewQuestions = [q1];
                currentQuestionIdx = 0;

                // Update stepper label
                if (step2Label) {
                    step2Label.textContent = selectedMode === 'technical'
                        ? 'Technical Track'
                        : 'Behavioral Track';
                }

                // Switch UI
                step1.classList.remove('active');
                step2.classList.add('active');
                resumeStepCard.classList.add('hidden');
                interviewStudioCard.classList.remove('hidden');

                resultsSection.classList.add('hidden');
                el('conversation').classList.remove('hidden');
                el('historyBtn').disabled=openAuthBtn.disabled=true;
                displayQuestion(0);
                end=Date.now()+data.seconds*1000;
                countdown();
                timer=setInterval(countdown,200);
                if(demo){
                    liveEmotionText.textContent='Sample';
                    for(const answer of ['I checked the file signature and handled damaged documents in the PyMuPDF pipeline.', 'I tested extraction on a set of handwritten examples and checked for missing fields.', 'I used integration tests to catch malformed documents before release.']){
                        if(finished||!await submitAnswer(answer))break;
                    }
                }else if(el('cam').checked) initWebcam();
                else {liveEmotionText.textContent='Off';el('switchCam').textContent='Enable camera'}
            } else {
                if (res.status === 401) logoutBtn.click();
                alert(res.status === 401 ? 'Please sign in again or retry as a guest.' : data.detail || 'Failed to parse resume.');
                el('demo').disabled=false; startInterviewBtn.disabled = false;
                startInterviewBtn.innerHTML = '<i class="fa-solid fa-play"></i> Parse Resume & Choose Interview Mode';
            }
        } catch (err) {
            alert('Network error while initialising interview.');
            el('demo').disabled=false; startInterviewBtn.disabled = false;
            startInterviewBtn.innerHTML = '<i class="fa-solid fa-play"></i> Parse Resume & Choose Interview Mode';
        }
    }

    // -----------------------------------------------------------------------
    // Display current question
    // -----------------------------------------------------------------------
    

    function displayQuestion(idx) {
        const qObj = interviewQuestions[idx];
        if(!qObj)throw Error('The server did not return a question. Please restart the interview.');
        el('questionContext').textContent=[qObj.source,qObj.reason,qObj.label].filter(Boolean).join(' · ');
        currentQuestionText.textContent = qObj.question;
        questionCounter.textContent     = `Question ${idx + 1} of ${TOTAL_QUESTIONS}`;

        const phase = (qObj.phase || (selectedMode === 'technical' ? 'Technical' : 'Behavioral')).toLowerCase();
        if (phase === 'technical') {
            currentPhaseBadge.className = "phase-badge phase-tech";
            currentPhaseBadge.innerHTML = '<i class="fa-solid fa-laptop-code"></i> TECHNICAL TRACK';
        } else {
            currentPhaseBadge.className = "phase-badge phase-behavioral";
            currentPhaseBadge.innerHTML = '<i class="fa-solid fa-comments"></i> BEHAVIORAL TRACK';
        }

        // Progress stepper
        if (idx === 0) {
            step2.classList.add('active');
            step3.classList.remove('active');
        } else {
            step2.classList.remove('active');
            step3.classList.add('active');
        }

        recordingStatusText.textContent = "Click Start Recording to respond";
        startRecordBtn.classList.remove('hidden');
        stopRecordBtn.classList.add('hidden');
        audioWaveVisual.classList.add('hidden');
    }

    // -----------------------------------------------------------------------
    // Webcam & Emotion
    // -----------------------------------------------------------------------
    async function initWebcam() {
        try {
            const request=++cameraRequest;
            const stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:640},height:{ideal:480}}});
            if(finished||request!==cameraRequest){stream.getTracks().forEach(t=>t.stop());return}
            webcamStream=stream;
            el('switchCam').textContent='Turn camera off';
            startEmotionTracking();
            webcamFeed.srcObject = webcamStream;
        } catch (err) {
            console.error("Webcam access error:", err);
            liveEmotionText.textContent = 'Camera unavailable';el('switchCam').textContent='Retry camera';
        }
    }

    function startEmotionTracking() {
        if (emotionInterval) clearInterval(emotionInterval);
        emotionInterval = setInterval(async () => {
            if (framePending || !webcamFeed || !webcamFeed.videoWidth) return;
            const canvas = document.createElement('canvas');
            canvas.width = 480;
            canvas.height = Math.round(480*webcamFeed.videoHeight/webcamFeed.videoWidth);
            const ctx = canvas.getContext('2d');
            ctx.drawImage(webcamFeed, 0, 0, canvas.width, canvas.height);
            const frame = canvas.toDataURL('image/jpeg', 0.6);
            try {
                framePending = true;
                const res  = await interviewPost('/api/analyze-frame', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ frame, username: currentUser })
                });
                const data = await res.json();
                if (data.emotion) {
                    liveEmotionText.textContent = data.emotion;
                    console.log(`[Emotion] Live frame emotion detected: ${data.emotion}`);
                }
            } catch (err) {
                console.warn("[Emotion] Frame analysis call warning:", err);
            } finally { framePending = false;
            }
        }, 2000);
    }

    function stopEmotionTracking() {
        if (emotionInterval) clearInterval(emotionInterval);
        if (webcamStream)    webcamStream.getTracks().forEach(t => t.stop());
    }

    // -----------------------------------------------------------------------
    el('switchCam').onclick=()=>{
        if(!webcamStream){initWebcam();return}
        stopEmotionTracking();
        webcamStream=null;
        webcamFeed.srcObject=null;
        liveEmotionText.textContent='Off';
        el('switchCam').textContent='Enable camera';
    };
    function lock(value){
        busy=value;
        for(const button of [startRecordBtn,el('finish'),el('send'),el('typed')])button.disabled=value;
    }
    function countdown(){
        const left=Math.max(0,Math.ceil((end-Date.now())/1000));
        el('clock').textContent=String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0');
        if(left<=2&&!busy&&!finished){
            if(mediaRecorder?.state==='recording'||el('typed').value.trim()||!left) finish();
        }
        if(!left){closing=true;stopEmotionTracking();clearInterval(timer)}
    }
    startRecordBtn.onclick=async()=>{
        if(busy||finished)return;
        let stream;
        startRecordBtn.disabled=true;
        el('send').disabled=el('typed').disabled=true;
        try{
            stream=await navigator.mediaDevices.getUserMedia({audio:true});
            if(finished||closing||busy){stream.getTracks().forEach(t=>t.stop());return}
            mediaRecorder=new MediaRecorder(stream);
            audioChunks=[];
            mediaRecorder.ondataavailable=e=>audioChunks.push(e.data);
            mediaRecorder.onstop=()=>{
                clearTimeout(automaticStop);
                stream.getTracks().forEach(t=>t.stop());
                audioWaveVisual.classList.add('hidden');
                stopRecordBtn.classList.add('hidden');
                submitAnswer(new Blob(audioChunks,{type:mediaRecorder.mimeType}));
            };
            mediaRecorder.start();
            automaticStop=setTimeout(()=>stopRecordBtn.click(),298000);
            startRecordBtn.classList.add('hidden');
            stopRecordBtn.classList.remove('hidden');
            audioWaveVisual.classList.remove('hidden');
            recordingStatusText.textContent='Recording your voice answer…';
        }catch{
            stream?.getTracks().forEach(t=>t.stop());
            if(!finished)lock(false);
            recordingStatusText.textContent='Check microphone permission or type your answer below.';
        }
    };
    stopRecordBtn.onclick=()=>{
        if(mediaRecorder?.state==='recording'){lock(true);mediaRecorder.stop()}
    };
    function finish(){
        if(busy||finished)return;
        closing=true;
        if(mediaRecorder?.state==='recording')stopRecordBtn.click();
        else if(el('typed').value.trim())submitAnswer(el('typed').value.trim());
        else runFinalEvaluation();
    }
    el('finish').onclick=finish;
    el('send').onclick=()=>{
        const text=el('typed').value.trim();
        if(text)submitAnswer(text);
    };
    async function submitAnswer(value){
        lock(true);
        recordingStatusText.textContent='Processing your answer…';
        try{
            const n=currentQuestionIdx+1;
            let response;
            if(typeof value==='string'){
                response=await interviewPost('/api/answer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:value,question_count:n})});
            }else{
                const form=new FormData();
                form.set('audio',value,'recording.media');
                form.set('question_count',n);
                response=await interviewPost('/api/upload-audio',{method:'POST',body:form});
            }
            const data=await response.json();
            if(!response.ok)throw Error(data.detail||'Unable to process your answer');
            write(el('memory'),'strong',currentQuestionText.textContent);
            write(el('memory'),'p',data.transcription);
            el('typed').value='';
            if(data.is_completed||closing||Date.now()>=end){await runFinalEvaluation();return true}
            interviewQuestions.push(data.next_question);
            displayQuestion(++currentQuestionIdx);
            lock(false);
            return true;
        }catch(error){
            recordingStatusText.textContent=error.message;
            if(Date.now()>=end){await runFinalEvaluation();alert('Last answer could not be saved. '+error.message)}
            else{
                closing=false;lock(false);
                startRecordBtn.classList.remove('hidden');
            }
            return false;
        }
    }
    window.addEventListener('pagehide',()=>{
        stopEmotionTracking();
        mediaRecorder?.stream.getTracks().forEach(t=>t.stop());
    });
    const guestReports=()=>JSON.parse(sessionStorage.getItem('interviewReports')||'[]');
    el('dismiss').onclick=()=>el('history').close();
    el('historyBtn').onclick=async()=>{
        const past=el('past');
        past.textContent='Loading…';
        el('history').showModal();
        try{
            let rows=guestReports();
            if(authToken){
                const r=await fetch('/api/history',{headers:{Authorization:'Bearer '+authToken}});
                if(!r.ok)throw Error('Sign in again to load account history.');
                rows=await r.json();
            }
            past.replaceChildren();
            const scores=rows.filter(r=>!r.demo&&r.assessment.score!=null).map(r=>r.assessment.score);
            write(past,'p',(authToken?'Account':'This tab')+' · '+rows.length+' reports'+(scores.length?' · Average '+Math.round(scores.reduce((a,b)=>a+b,0)/scores.length)+' · Best '+Math.max(...scores):''));
            for(const row of rows){
                const button=write(past,'button',(row.demo?'Sample · ':'')+row.date.replace('T',' ')+' · '+row.mode+' · '+(row.assessment.score??'Unscored'));
                button.className='btn-secondary';
                button.onclick=()=>{
                    el('history').close();
                    resultsSection.classList.remove('hidden');
                    renderEvaluationResults(row);
                };
            }
        }catch(e){past.textContent=e.message}
    };
    const retry = document.getElementById('retryReport');
    retry.addEventListener('click', runFinalEvaluation);
    async function runFinalEvaluation() {
        finished=true;
        clearInterval(timer);
        stopEmotionTracking();
        el('conversation').classList.add('hidden');
        step2.classList.remove('active');
        rootFilePath.textContent='Preparing report…';
        retry.classList.add('hidden');
        step3.classList.remove('active');
        step4.classList.add('active');
        interviewStudioCard.classList.add('hidden');
        resultsSection.classList.remove('hidden');

        const formData = new FormData();
        formData.append('username', currentUser);

        try {
            const res  = await interviewPost('/api/evaluate-interview?finish=true', { method: 'POST', body: formData });
            const data = await res.json();
            if (res.ok) {
                data.demo=demo;
                if(demo)data.evaluation_report='SAMPLE ANSWERS\n'+data.evaluation_report;
                if(!authToken){try{sessionStorage.setItem('interviewReports',JSON.stringify([data,...guestReports()].slice(0,15)))}catch{}}
                el('historyBtn').disabled=false;
                renderEvaluationResults(data);
            } else {
                throw new Error('Evaluation failed');
            }
        } catch {
            retry.classList.remove('hidden');
            rootFilePath.textContent = 'Evaluation failed. Please retry.';
        }
    }

    function renderEvaluationResults(data) {
        const block=el('assessment');
        block.replaceChildren();
        const a=data.assessment;
        write(block,'h3',(data.demo?'Sample · ':'')+data.reason+' · '+a.rows.length+'/'+data.limit+' answers · '+(a.score==null?'Unscored':a.score+'/100'));
        if(a.rows.length)write(block,'p','Content '+a.content+' (75%) · Explanation '+a.detail+' (25%). Voice and face estimates are experimental and unscored.');
        if(data.focus.job.length)write(block,'p','Job matches: '+(data.focus.matched.join(', ')||'None detected')+' · Missing from resume: '+(data.focus.unmentioned.join(', ')||'None detected'));
        a.rows.forEach((row,i)=>{
            const d=write(block,'details','');
            write(d,'summary','Q'+(i+1)+' · '+row.topic+' · '+row.score+'/100 · '+row.source);
            for(const value of [row.question_context,row.question,row.answer,row.feedback,'Review: '+row.reference].filter(Boolean))write(d,'p',value);
        });
        currentReportContent = data.evaluation_report;
        rootFilePath.textContent = data.root_summary_filepath;

        const voice = data.voice_confidence || {};
        evalConfidenceLabel.textContent = Number.isFinite(voice.confident_prob)
            ? voice.prediction.toUpperCase() + ' (P(confident) ' + (voice.confident_prob * 100).toFixed(1) + '%)'
            : 'Unavailable';
        evalConfidenceDetail.textContent = voice.message || "PyTorch 40-MFCC Feature Model";

        evalEmotionLabel.textContent = data.dominant_emotion || "Unavailable";

        const vocab = data.vocabulary || {};
        evalVocabLabel.textContent  = vocab.error ? 'Unavailable' : `Diversity: ${vocab.lexical_diversity ?? 'Unavailable'} | ${vocab.sentiment || 'Unavailable'}`;
        evalVocabDetail.textContent = `Professional Words: ${(vocab.used_vocab || []).join(', ') || 'Standard'}`;

        parsedTextPre.textContent = data.evaluation_report;
        renderLLMFeedback(data.vocabulary || {});
        resultsSection.scrollIntoView({ behavior: 'smooth' });
    }

    function renderLLMFeedback(vocab) {
        // Remove any existing feedback card
        const existing = document.getElementById('llmFeedbackCard');
        if (existing) existing.remove();

        const llmText = vocab.llm_feedback || '';
        if (!llmText) return;

        const card = document.createElement('div');
        card.id = 'llmFeedbackCard';
        card.className = 'llm-feedback-card glass-card';
        card.innerHTML = `
            <div class="llm-feedback-header">
                <span class="llm-icon"><i class="fa-solid fa-brain"></i></span>
                <div>
                    <h4>AI Language Coach — Vocabulary Improvement Plan</h4>
                    <span class="llm-subtitle">Based on this interview</span>
                </div>
            </div>
            <pre class="llm-feedback-body"></pre>
        `;

        card.querySelector('pre').textContent = llmText;
        const analyticsRow = document.querySelector('.analytics-row');
        if (analyticsRow) {
            analyticsRow.insertAdjacentElement('afterend', card);
        } else {
            resultsSection.appendChild(card);
        }
    }

    // -----------------------------------------------------------------------
    // Copy / Download Report
    // -----------------------------------------------------------------------
    copyTextBtn.addEventListener('click', () => {
        if (!currentReportContent) return;
        navigator.clipboard.writeText(currentReportContent).then(() => {
            const orig = copyTextBtn.innerHTML;
            copyTextBtn.innerHTML = '<i class="fa-solid fa-check"></i> Copied!';
            setTimeout(() => copyTextBtn.innerHTML = orig, 2000);
        });
    });

    downloadTextBtn.addEventListener('click', () => {
        if (!currentReportContent) return;
        const blob = new Blob([currentReportContent], { type: 'text/plain;charset=utf-8' });
        const url  = URL.createObjectURL(blob);
        const a    = document.createElement('a');
        a.href     = url;
        a.download = 'interview_summary.txt';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    });
});
