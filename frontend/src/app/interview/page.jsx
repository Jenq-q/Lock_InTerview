"use client";
import { useState, useRef, useCallback, useEffect } from "react";
import { useTTS } from "../hooks/useTTS";
import { useRouter } from "next/navigation";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const BRIDGES = [
  "That's a great example. Let me ask you something different —",
  "Interesting. Building on that —",
  "I appreciate the detail there. Moving on —",
  "Good. Let's shift gears a bit —",
  "Thanks for sharing that. Next —",
];

const S = {
  IDLE:"idle", LOADING:"loading", SPEAKING:"speaking",
  LISTENING:"listening", PROCESSING:"processing", REPORT:"report"
};

const fmt   = s => `${Math.floor(s/60).toString().padStart(2,"0")}:${(s%60).toString().padStart(2,"0")}`;
const bridge = () => BRIDGES[Math.floor(Math.random()*BRIDGES.length)];

// ── Sub-components ─────────────────────────────────────────────────
function Wave({ active }) {
  return (
    <div style={{display:"flex",alignItems:"center",gap:"3px",height:"48px"}}>
      {Array.from({length:32}).map((_,i)=>(
        <div key={i} style={{
          width:"3px",borderRadius:"99px",background:"#111",minHeight:"3px",maxHeight:"44px",
          animation:active?`wave ${0.6+(i%7)*0.1}s ease-in-out infinite alternate`:"none",
          animationDelay:active?`${(i*35)%700}ms`:"0ms",
          height:active?undefined:"3px", opacity:active?1:0.2,transition:"opacity 0.4s"
        }}/>
      ))}
      <style>{`
        @keyframes wave   {from{height:3px}to{height:40px}}
        @keyframes fadeUp {from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
        @keyframes fadeIn {from{opacity:0}to{opacity:1}}
        @keyframes spin   {to{transform:rotate(360deg)}}
        @keyframes pulse  {0%,100%{opacity:1}50%{opacity:0.3}}
      `}</style>
    </div>
  );
}

function Bubble({ text, speaker }) {
  const isUser = speaker === "user";
  return (
    <div style={{display:"flex",justifyContent:isUser?"flex-end":"flex-start",animation:"fadeUp 0.35s ease"}}>
      <div style={{
        maxWidth:"78%",padding:"14px 18px",fontSize:"15px",lineHeight:1.6,
        fontFamily:"'Georgia',serif",
        borderRadius: isUser?"18px 18px 4px 18px":"18px 18px 18px 4px",
        background: isUser?"#111":"#f0efed",
        color: isUser?"#fff":"#222",
      }}>
        {text}
      </div>
    </div>
  );
}

function Timer({ running }) {
  const [sec,setSec] = useState(0);
  const ref = useRef(null);
  useEffect(()=>{
    if(running){ setSec(0); ref.current=setInterval(()=>setSec(s=>s+1),1000); }
    else clearInterval(ref.current);
    return ()=>clearInterval(ref.current);
  },[running]);
  return <span style={{fontFamily:"'DM Mono',monospace",fontSize:"12px",color:sec>120?"#c0392b":"#aaa"}}>{fmt(sec)}</span>;
}

function Dots({ total, current }) {
  return (
    <div style={{display:"flex",gap:"6px",alignItems:"center"}}>
      {Array.from({length:total}).map((_,i)=>(
        <div key={i} style={{
          height:"5px",borderRadius:"3px",
          width: i===current?"20px":"5px",
          background: i<current?"#111":i===current?"#111":"#ddd",
          transition:"all 0.4s ease",
        }}/>
      ))}
    </div>
  );
}

// ── Main component ─────────────────────────────────────────────────
export default function InterviewRoom() {
  const router = useRouter();

  const [phase,       setPhase]       = useState(S.IDLE);
  const [questions,   setQuestions]   = useState([]);   // [{id,text,answer,tier,subject}]
  const [cvProfile,   setCvProfile]   = useState(null);
  const [qi,          setQi]          = useState(0);
  const [log,         setLog]         = useState([]);
  const [sessionData, setSessionData] = useState([]);   // [{question,reference,candidate,subject}]
  const [scorecard,   setScorecard]   = useState(null);
  const [isListening, setIsListening] = useState(false);
  const [status,      setStatus]      = useState("");
  const [error,       setError]       = useState("");

  const mrRef  = useRef(null);
  const acRef  = useRef([]);
  const endRef = useRef(null);

  useEffect(()=>{ endRef.current?.scrollIntoView({behavior:"smooth"}); },[log]);

  // Load questions from sessionStorage (set by dashboard after CV processing)
  useEffect(()=>{
    const cvText = sessionStorage.getItem("cv_text") || "";
    if (!cvText) { setError("No CV data. Please go back and upload your CV."); return; }

    setPhase(S.LOADING); setStatus("Generating your personalised questions…");

    fetch(`${API}/questions/generate`, {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ cv_text: cvText, num_questions: 5 }),
    })
      .then(r => { if(!r.ok) return r.json().then(e=>{throw new Error(e.detail||"Question generation failed")}); return r.json(); })
      .then(data => {
        setQuestions(data.questions);
        setCvProfile(data.cv_profile);
        setPhase(S.IDLE); setStatus("");
      })
      .catch(e => { setError(e.message); setPhase(S.IDLE); });
  }, []);

  const addLog = useCallback((speaker,text)=>{
    setLog(prev=>[...prev,{speaker,text,id:Date.now()+Math.random()}]);
  },[]);

  const { speak, cancel: cancelTTS } = useTTS();

  // Recording
  const killRec = ()=>new Promise(res=>{
    const rec=mrRef.current;
    if(!rec||rec.state==="inactive") return res();
    rec.onstop=()=>{ try{rec.stream.getTracks().forEach(t=>t.stop());}catch(e){} mrRef.current=null; res(); };
    try{rec.stop();}catch(e){res();}
  });

  const startRec = async()=>{
    await killRec(); await new Promise(res=>setTimeout(res,300));
    try{
      const stream = await navigator.mediaDevices.getUserMedia({audio:true});
      const mime   = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")?"audio/webm;codecs=opus":"";
      const rec    = new MediaRecorder(stream, mime?{mimeType:mime}:{});
      acRef.current = [];
      rec.ondataavailable=e=>{if(e.data.size>0)acRef.current.push(e.data);};
      rec.start(250); mrRef.current=rec; setIsListening(true);
    } catch(e){ setError("Microphone access denied."); }
  };

  const stopRec = ()=>new Promise(res=>{
    const rec=mrRef.current;
    if(!rec||rec.state==="inactive") return res(null);
    rec.onstop=()=>{
      setTimeout(()=>{
        const blob = new Blob(acRef.current,{type:rec.mimeType||"audio/webm"});
        try{rec.stream.getTracks().forEach(t=>t.stop());}catch(e){}
        mrRef.current=null; setIsListening(false); res(blob);
      },100);
    };
    rec.stop();
  });

  // STT
  const transcribe = async(blob)=>{
    const fd  = new FormData();
    const ext = blob.type.includes("webm")?"webm":blob.type.includes("ogg")?"ogg":"wav";
    fd.append("audio", blob, `answer.${ext}`);
    const r = await fetch(`${API}/stt/transcribe`,{method:"POST",body:fd});
    if(!r.ok){const e=await r.json().catch(()=>({}));throw new Error(e.detail||`STT ${r.status}`);}
    return (await r.json()).text;
  };

  // Score one answer against reference
  const scoreAnswer = async(qIdx, candidateText)=>{
    const q = questions[qIdx];
    try{
      const r = await fetch(`${API}/feedback/answer`,{
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({
          question_id:   q.id,
          question_text: q.text,
          reference:     q.answer,
          candidate:     candidateText,
          subject:       q.subject,
          tier:          q.tier,
        }),
      });
      return r.ok ? await r.json() : null;
    } catch(e){ return null; }
  };

  // Run a question
  const runQuestion = useCallback(async(index, isFirst)=>{
    const q = questions[index];
    setPhase(S.SPEAKING);
    const spoken = isFirst ? q.text : bridge()+" "+q.text;
    setStatus("Interviewer is speaking…");
    addLog("interviewer", q.text);
    await speak(spoken);
    setPhase(S.LISTENING); setStatus("Listening…");
    await startRec();
  },[questions,addLog,speak]);

  // Begin interview
  const begin = useCallback(async()=>{
    if(!questions.length) return;
    setLog([]); setSessionData([]); setScorecard(null); setQi(0); setError("");
    setPhase(S.SPEAKING);
    const intro = `Hi, thanks for joining today. I'll be asking you ${questions.length} questions. Answer naturally and click Done when you're finished with each one.`;
    addLog("interviewer", intro);
    await speak(intro);
    await runQuestion(0, true);
  },[questions,addLog,speak,runQuestion]);

  // Done answering
  const done = useCallback(async()=>{
    setPhase(S.PROCESSING); setIsListening(false); setStatus("Transcribing…");
    const blob = await stopRec();
    if(!blob||blob.size<1000){ setError("Audio too short. Try again."); setPhase(S.LISTENING); await startRec(); return; }
    let text="";
    try{ text=await transcribe(blob); }
    catch(e){ setError(e.message); setPhase(S.LISTENING); await startRec(); return; }
    if(!text.trim()){ setError("No speech detected. Try again."); setPhase(S.LISTENING); await startRec(); return; }
    addLog("user", text);

    const q = questions[qi];
    const entry = {
      question_id:   q.id,
      question_text: q.text,
      reference:     q.answer,
      candidate:     text,
      subject:       q.subject,
      tier:          q.tier,
    };
    const newSession = [...sessionData, entry];
    setSessionData(newSession);

    const next = qi + 1;
    if(next >= questions.length){
      // All answered — get full scorecard
      setPhase(S.SPEAKING); setStatus("Generating report…");
      const outro = "Great — that's all my questions. Thank you for your time. Building your report now.";
      addLog("interviewer", outro);
      await speak(outro);
      await buildReport(newSession);
    } else {
      setQi(next);
      await runQuestion(next, false);
    }
  },[qi,questions,sessionData,addLog,runQuestion]);

  // Build full session report
  const buildReport = async(session)=>{
    setStatus("Scoring your answers…");
    try{
      const r = await fetch(`${API}/feedback/session`,{
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({
          answers:   session,
          cv_skills: cvProfile?.skills  || [],
          cv_role:   cvProfile?.role    || "software engineer",
          cv_topics: cvProfile?.topics  || [],
        }),
      });
      if(r.ok){ setScorecard(await r.json()); }
    }catch(e){ console.error("Scorecard failed:", e); }
    setPhase(S.REPORT); setStatus("");
  };

  const reset = ()=>{
    cancelTTS(); killRec();
    setPhase(S.IDLE); setQi(0); setLog([]); setSessionData([]);
    setScorecard(null); setStatus(""); setError(""); setIsListening(false);
  };

  const isSpeaking   = phase===S.SPEAKING;
  const isProcessing = phase===S.PROCESSING;

  // ── Render ─────────────────────────────────────────────────────
  return (
    <div style={{minHeight:"100vh",background:"#fafaf9",display:"flex",flexDirection:"column",fontFamily:"'Georgia',serif",color:"#111"}}>

      {/* Header */}
      <header style={{padding:"18px 32px",borderBottom:"1px solid #e8e8e5",display:"flex",justifyContent:"space-between",alignItems:"center",background:"#fafaf9",position:"sticky",top:0,zIndex:10}}>
        <div style={{display:"flex",alignItems:"center",gap:"10px"}}>
          <div style={{width:"8px",height:"8px",borderRadius:"50%",
            background:phase===S.LISTENING?"#27ae60":phase===S.SPEAKING?"#2980b9":phase===S.PROCESSING?"#e67e22":"#ccc",
            animation:(phase===S.LISTENING||phase===S.PROCESSING)?"pulse 1.4s ease-in-out infinite":"none"}}/>
          <span style={{fontSize:"12px",letterSpacing:"0.12em",textTransform:"uppercase",color:"#999",fontFamily:"'DM Mono',monospace"}}>
            {{idle:"Ready",loading:"Loading",speaking:"Interviewer",listening:"Listening",processing:"Processing",report:"Report"}[phase]}
          </span>
        </div>
        {phase!==S.IDLE&&phase!==S.LOADING&&phase!==S.REPORT&&questions.length>0&&(
          <Dots total={questions.length} current={qi}/>
        )}
        <div style={{display:"flex",alignItems:"center",gap:"16px"}}>
          {phase===S.LISTENING&&<Timer running/>}
          <button onClick={()=>router.push("/dashboard")} style={{background:"none",border:"none",cursor:"pointer",fontSize:"13px",color:"#bbb",fontFamily:"inherit"}}>← Back</button>
        </div>
      </header>

      {/* Main */}
      <main style={{flex:1,overflowY:"auto",padding:"32px 24px",maxWidth:"680px",margin:"0 auto",width:"100%"}}>

        {error&&(
          <div style={{background:"#fff3f3",border:"1px solid #fcc",borderRadius:"8px",padding:"12px 16px",fontSize:"13px",color:"#c0392b",marginBottom:"20px",display:"flex",justifyContent:"space-between",alignItems:"center"}}>
            <span>⚠ {error}</span>
            <button onClick={()=>setError("")} style={{background:"none",border:"none",cursor:"pointer",color:"#c0392b",fontSize:"18px"}}>×</button>
          </div>
        )}

        {/* LOADING */}
        {phase===S.LOADING&&(
          <div style={{display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",minHeight:"60vh",gap:"16px",color:"#888",animation:"fadeIn 0.4s ease"}}>
            <div style={{width:"32px",height:"32px",border:"2px solid #e0e0e0",borderTopColor:"#111",borderRadius:"50%",animation:"spin 0.9s linear infinite"}}/>
            <span style={{fontSize:"15px"}}>{status}</span>
          </div>
        )}

        {/* IDLE */}
        {phase===S.IDLE&&questions.length>0&&(
          <div style={{display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",minHeight:"60vh",gap:"28px",animation:"fadeIn 0.5s ease",textAlign:"center"}}>
            <div>
              <h1 style={{fontSize:"clamp(24px,5vw,36px)",fontWeight:"400",letterSpacing:"-0.02em",marginBottom:"10px"}}>Ready for your interview?</h1>
              <p style={{color:"#999",fontSize:"16px",lineHeight:1.6,maxWidth:"400px"}}>
                {questions.length} personalised questions based on your CV.<br/>Answer naturally — click Done when finished.
              </p>
              {cvProfile&&(
                <div style={{display:"flex",flexWrap:"wrap",gap:"6px",justifyContent:"center",marginTop:"12px"}}>
                  {cvProfile.skills?.slice(0,6).map(s=>(
                    <span key={s} style={{background:"#f0efed",borderRadius:"20px",padding:"4px 12px",fontSize:"12px",color:"#666"}}>{s}</span>
                  ))}
                </div>
              )}
            </div>
            <div style={{background:"#f3f3f0",borderRadius:"12px",padding:"18px 24px",fontSize:"14px",color:"#777",lineHeight:1.8,textAlign:"left"}}>
              <div>🎙 Allow microphone access when prompted</div>
              <div>🔊 Questions will be spoken aloud</div>
              <div>✋ Click <strong>Done</strong> when you finish each answer</div>
            </div>
            <button onClick={begin} style={css.btn}>Begin Interview</button>
          </div>
        )}

        {/* Conversation */}
        {phase!==S.IDLE&&phase!==S.LOADING&&phase!==S.REPORT&&(
          <div style={{display:"flex",flexDirection:"column",gap:"16px"}}>
            {log.map(entry=>(
              <Bubble key={entry.id} text={entry.text} speaker={entry.speaker}/>
            ))}
            {isSpeaking&&(
              <div style={{display:"flex",justifyContent:"flex-start",animation:"fadeIn 0.3s ease"}}>
                <div style={{padding:"14px 18px",borderRadius:"18px 18px 18px 4px",background:"#f0efed",display:"flex",gap:"5px",alignItems:"center"}}>
                  {[0,1,2].map(i=>(<div key={i} style={{width:"7px",height:"7px",borderRadius:"50%",background:"#999",animation:"pulse 1.2s ease-in-out infinite",animationDelay:`${i*0.2}s`}}/>))}
                </div>
              </div>
            )}
            {isProcessing&&(
              <div style={{display:"flex",justifyContent:"flex-end",animation:"fadeIn 0.3s ease"}}>
                <div style={{padding:"14px 18px",borderRadius:"18px 18px 4px 18px",background:"#333",display:"flex",gap:"5px",alignItems:"center"}}>
                  {[0,1,2].map(i=>(<div key={i} style={{width:"7px",height:"7px",borderRadius:"50%",background:"#888",animation:"pulse 1.2s ease-in-out infinite",animationDelay:`${i*0.2}s`}}/>))}
                </div>
              </div>
            )}
            <div ref={endRef}/>
          </div>
        )}

        {/* REPORT */}
        {phase===S.REPORT&&scorecard&&(
          <div style={{display:"flex",flexDirection:"column",gap:"32px",animation:"fadeUp 0.5s ease"}}>
            {/* Header */}
            <div>
              <div style={css.label}>Session complete</div>
              <h2 style={{fontSize:"26px",fontWeight:"400",letterSpacing:"-0.02em",margin:"8px 0 4px"}}>Interview Report</h2>

              {/* Score overview */}
              <div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:"12px",marginTop:"20px"}}>
                {[
                  ["Overall Score",    `${scorecard.overall_score}/100`],
                  ["Grade",            scorecard.overall_grade],
                  ["Readiness",        scorecard.interview_readiness],
                  ["Pass Rate",        `${scorecard.pass_rate}%`],
                  ["Semantic Match",   `${scorecard.semantic_score}%`],
                  ["Concept Coverage", `${scorecard.concept_coverage_score}%`],
                ].map(([label,value])=>(
                  <div key={label} style={{background:"#fff",border:"1px solid #e8e8e5",borderRadius:"10px",padding:"14px 16px"}}>
                    <div style={css.cardLabel}>{label}</div>
                    <div style={{fontSize:"18px",fontWeight:"500",color:"#111",marginTop:"4px"}}>{value}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Strengths & improvements */}
            {(scorecard.strength_areas?.length>0||scorecard.improvement_areas?.length>0)&&(
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:"12px"}}>
                <div style={{...css.card,borderLeft:"3px solid #27ae60"}}>
                  <div style={css.cardLabel}>Strengths</div>
                  {scorecard.strength_areas.map(s=><div key={s} style={{fontSize:"13px",color:"#333",marginTop:"4px"}}>✓ {s}</div>)}
                </div>
                <div style={{...css.card,borderLeft:"3px solid #e74c3c"}}>
                  <div style={css.cardLabel}>Needs Work</div>
                  {scorecard.improvement_areas.map(s=><div key={s} style={{fontSize:"13px",color:"#333",marginTop:"4px"}}>△ {s}</div>)}
                </div>
              </div>
            )}

            {/* Priority actions */}
            {scorecard.priority_actions?.length>0&&(
              <div style={css.card}>
                <div style={css.cardLabel}>Priority Actions</div>
                {scorecard.priority_actions.map((a,i)=>(
                  <div key={i} style={{fontSize:"13px",color:"#555",marginTop:"8px",lineHeight:1.6}}>
                    {i+1}. {a}
                  </div>
                ))}
              </div>
            )}

            {/* Per-question breakdown */}
            <div>
              <div style={{...css.label,marginBottom:"16px"}}>Question Breakdown</div>
              {scorecard.per_question?.map((r,i)=>(
                <div key={i} style={{borderTop:"1px solid #e8e8e5",paddingTop:"24px",marginTop:"24px"}}>
                  <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:"10px"}}>
                    <div style={css.label}>Q{r.question_id||i+1} · {r.subject||"general"}</div>
                    <div style={{
                      fontSize:"12px",fontWeight:"500",
                      color: r.score>=70?"#27ae60":r.score>=50?"#e67e22":"#e74c3c",
                      fontFamily:"'DM Mono',monospace",
                    }}>{r.score}/100 · {r.grade}</div>
                  </div>
                  <p style={{fontSize:"15px",lineHeight:1.65,color:"#333",margin:"0 0 12px"}}>{r.question_text}</p>
                  <div style={css.card}>
                    <div style={css.cardLabel}>Your Answer</div>
                    <p style={{fontSize:"13px",lineHeight:1.75,color:"#555",margin:0}}>{r.candidate}</p>
                  </div>
                  <div style={{...css.card,marginTop:"10px",background:"#f7f7f4"}}>
                    <div style={css.cardLabel}>Feedback</div>
                    <p style={{fontSize:"13px",lineHeight:1.75,color:"#666",margin:"0 0 8px"}}>{r.feedback}</p>
                    <div style={{display:"flex",flexWrap:"wrap",gap:"6px",marginTop:"8px"}}>
                      {[["Alignment",r.alignment],["Risk",r.hallucination_risk],["Coverage",`${Math.round((r.coverage||0)*100)}%`]].map(([k,v])=>(
                        <span key={k} style={{fontSize:"11px",background:"#ebebeb",borderRadius:"4px",padding:"2px 8px",color:"#888"}}>
                          {k}: {v}
                        </span>
                      ))}
                      {r.missing_terms?.slice(0,3).map(t=>(
                        <span key={t} style={{fontSize:"11px",background:"#fdeaea",borderRadius:"4px",padding:"2px 8px",color:"#c0392b"}}>
                          missing: {t}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <div style={{display:"flex",gap:"12px"}}>
              <button onClick={reset} style={css.ghost}>Retry Interview</button>
              <button onClick={()=>router.push("/dashboard")} style={css.btn}>Back to Dashboard</button>
            </div>
          </div>
        )}

        {/* Report without scorecard (API failed) */}
        {phase===S.REPORT&&!scorecard&&(
          <div style={{textAlign:"center",padding:"48px 24px",color:"#999"}}>
            <p>Interview complete! (Scorecard unavailable)</p>
            <button onClick={reset} style={{...css.btn,marginTop:"16px"}}>Retry</button>
          </div>
        )}
      </main>

      {/* Bottom bar */}
      {phase===S.LISTENING&&(
        <div style={{borderTop:"1px solid #e8e8e5",padding:"20px 32px",display:"flex",alignItems:"center",justifyContent:"space-between",background:"#fafaf9",position:"sticky",bottom:0,maxWidth:"680px",margin:"0 auto",width:"100%",boxSizing:"border-box"}}>
          <Wave active={isListening}/>
          <button onClick={done} style={css.btn}>Done ✓</button>
        </div>
      )}

      {status&&phase!==S.IDLE&&phase!==S.LOADING&&phase!==S.REPORT&&(
        <div style={{textAlign:"center",padding:"8px",fontSize:"12px",color:"#bbb",fontFamily:"'DM Mono',monospace",letterSpacing:"0.05em"}}>
          {status}
        </div>
      )}
    </div>
  );
}

const css = {
  btn:      {padding:"12px 28px",background:"#111",color:"#fff",border:"none",borderRadius:"8px",fontSize:"14px",cursor:"pointer",fontFamily:"inherit"},
  ghost:    {padding:"10px 20px",background:"transparent",color:"#999",border:"1px solid #e0e0e0",borderRadius:"8px",fontSize:"13px",cursor:"pointer",fontFamily:"inherit"},
  card:     {background:"#fff",border:"1px solid #e8e8e5",borderRadius:"10px",padding:"16px 20px"},
  label:    {fontSize:"11px",letterSpacing:"0.14em",textTransform:"uppercase",color:"#bbb",fontFamily:"'DM Mono',monospace"},
  cardLabel:{fontSize:"10px",letterSpacing:"0.14em",textTransform:"uppercase",color:"#ccc",marginBottom:"8px",fontFamily:"'DM Mono',monospace"},
};