"use client";

import { useRef, useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import styles from "../../app/(auth)/dashboard/dashboard.module.css";
import { uploadCV, deleteCV, getCV } from "../../lib/supabse/storage";
import { createClient } from "../../lib/supabse/client";


type UploadStatus = "idle" | "uploading" | "success" | "error";

export default function DashContent() {
  const supabase = createClient();
  const router   = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [userName,     setUserName]     = useState("");
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [uploadStatus, setUploadStatus] = useState<UploadStatus>("idle");
  const [dragOver,     setDragOver]     = useState(false);
  const [errorMsg,     setErrorMsg]     = useState("");
  const [cvUrl,        setCvUrl]        = useState("");
  const [cvType,       setCvType]       = useState("");
  const [starting,     setStarting]     = useState(false);

  // Load user + existing CV
  useEffect(() => {
    const load = async () => {
      try {
        const { data: { user } } = await supabase.auth.getUser();
        if (user) {
          const name = user.user_metadata?.username ||
                       user.user_metadata?.full_name || "";
          setUserName(name);
        }
        const existing = await getCV();
        if (existing) {
          setCvUrl(existing.url);
          setCvType(existing.type || "");
          setUploadStatus("success");
        }
      } catch {}
    };
    load();
  }, []);

  const processFile = async (file: File) => {
    const allowed = ["application/pdf","image/jpeg","image/png",
                     "image/jpg","image/webp"];
    if (!allowed.includes(file.type)) {
      setErrorMsg("Please upload a PDF or image (JPG, PNG, WEBP).");
      setUploadStatus("error");
      return;
    }
    setErrorMsg("");
    setUploadStatus("uploading");
    setUploadedFile(file);
    try {
      const { url } = await uploadCV(file);
      setCvUrl(url);
      setCvType(file.type);
      setUploadStatus("success");
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed.");
      setUploadStatus("error");
      setUploadedFile(null);
    }
  };

  const handleRemove = async () => {
    try { await deleteCV(); } catch {}
    setUploadedFile(null);
    setUploadStatus("idle");
    setCvUrl(""); setCvType(""); setErrorMsg("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleStartInterview = async () => {
    if (uploadStatus !== "success") return;
    setStarting(true);
    try {
      // Fetch the CV file from Supabase URL and send to backend for processing
      const fileRes = await fetch(cvUrl);
      const blob    = await fileRes.blob();
      const fd      = new FormData();
      fd.append("file", blob, uploadedFile?.name || "cv.pdf");

      const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const cvRes = await fetch(`${API}/cv/process`, { method:"POST", body:fd });
      if (!cvRes.ok) {
        const e = await cvRes.json().catch(()=>({}));
        throw new Error(e.detail || "CV processing failed");
      }
      const { text: cvText } = await cvRes.json();

      // Store in sessionStorage for the interview page to pick up
      sessionStorage.setItem("cv_text", cvText);

      router.push("/interview");
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to start interview.");
      setStarting(false);
    }
  };

  const canStart = uploadStatus === "success";

  return (
    <div className={styles.dash}>
      <div className={styles.greeting}>
        <h1>
          Hello,{" "}
          <span className={styles.username}>{userName || "there"}</span>
        </h1>
        <p>Ready to take an interview?</p>

        {/* Hidden file input */}
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,image/*"
          style={{ display:"none" }}
          onChange={e => { const f = e.target.files?.[0]; if (f) processFile(f); }}
        />

        {/* Drop zone */}
        {(uploadStatus === "idle" || uploadStatus === "error") && (
          <div
            className={`${styles.dropZone} ${dragOver ? styles.dropZoneActive : ""}`}
            onDragOver={e => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => { e.preventDefault(); setDragOver(false); const f = e.dataTransfer.files?.[0]; if (f) processFile(f); }}
            onClick={() => fileInputRef.current?.click()}
          >
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
              <polyline points="17 8 12 3 7 8"/>
              <line x1="12" y1="3" x2="12" y2="15"/>
            </svg>
            <p>Drag &amp; drop your CV here, or <span>browse</span></p>
            <small>PDF, JPG, PNG, WEBP supported</small>
          </div>
        )}

        {uploadStatus === "error" && errorMsg && (
          <p style={{ color:"red", marginTop:"0.5rem" }}>❌ {errorMsg}</p>
        )}

        {uploadStatus === "uploading" && (
          <div className={styles.uploadStatus}>
            <div className={styles.spinner}/>
            <span>Uploading <strong>{uploadedFile?.name}</strong>…</span>
          </div>
        )}

        {uploadStatus === "success" && (
          <div className={styles.uploadSuccess}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="20 6 9 17 4 12"/>
            </svg>
            <span>{uploadedFile?.name || "CV uploaded"}</span>
            {cvUrl && (
              <a href={cvUrl} target="_blank" rel="noopener noreferrer"
                style={{ marginLeft:"0.5rem", fontSize:"0.8rem" }}>
                View
              </a>
            )}
            <button className={styles.removeBtn} onClick={handleRemove} title="Remove">✕</button>
          </div>
        )}


          </div>
        

        {/* Error from start */}
        {errorMsg && uploadStatus === "success" && (
          <p style={{ color:"red", marginTop:"0.5rem", fontSize:"14px" }}>❌ {errorMsg}</p>
        )}

        {/* Action buttons */}
        <div className={styles.buttons} style={{ marginTop:"1.5rem" }}>
          <button className={styles.btn}
            onClick={() => fileInputRef.current?.click()}>
            {uploadStatus === "success" ? "Change CV" : "Upload CV"}
          </button>

          <button
            className={`${styles.btn} ${!canStart || starting ? styles.btnDisabled : ""}`}
            disabled={!canStart || starting}
            onClick={handleStartInterview}
            title={!canStart ? "Upload your CV first" : ""}
          >
            {starting ? "Preparing…" : "Start Interview"}
          </button>
        </div>


      </div>
  );
}