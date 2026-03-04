"use client";
import { useRef, useState, useEffect } from "react";
import styles from '../../app/(auth)/dashboard/dashboard.module.css';
import { uploadCV, deleteCV, getCV } from "../../lib/supabse/storage";
import { createClient } from "../../lib/supabse/client";

export default function DashContent() {
  const supabase = createClient();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [userName, setUserName] = useState<string>("");
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [uploadStatus, setUploadStatus] = useState<"idle" | "uploading" | "success" | "error">("idle");
  const [dragOver, setDragOver] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [cvUrl, setCvUrl] = useState<string>("");

  // Load user info and existing CV on mount
  useEffect(() => {
    const loadUserAndCV = async () => {
      try {
        // Get logged in user
        const { data: { user } } = await supabase.auth.getUser();
        if (user) {
          const name = user.user_metadata?.username || user.user_metadata?.full_name || "";
          setUserName(name);
        }

        // Check if user already has a CV uploaded
        const existing = await getCV();
        if (existing) {
          setCvUrl(existing.url);
          setUploadStatus("success");
        }
      } catch (err) {
        // No existing CV, that's fine
      }
    };

    loadUserAndCV();
  }, []);

  const handleUploadClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) processFile(file);
  };

  const processFile = async (file: File) => {
    const allowedTypes = ["application/pdf", "image/jpeg", "image/png", "image/jpg"];
    if (!allowedTypes.includes(file.type)) {
      setErrorMsg("Please upload a PDF or image file (JPG, PNG).");
      setUploadStatus("error");
      return;
    }

    setErrorMsg("");
    setUploadStatus("uploading");
    setUploadedFile(file);

    try {
      const { url } = await uploadCV(file);
      setCvUrl(url);
      setUploadStatus("success");
    } catch (err: unknown) {
      if (err instanceof Error) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Upload failed. Please try again.");
      }
      setUploadStatus("error");
      setUploadedFile(null);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) processFile(file);
  };

  const handleRemove = async () => {
    try {
      await deleteCV();
    } catch (err) {
      // Ignore delete errors silently
    } finally {
      setUploadedFile(null);
      setUploadStatus("idle");
      setCvUrl("");
      setErrorMsg("");
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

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
          style={{ display: "none" }}
          onChange={handleFileChange}
        />

        {/* Drag & drop zone — shown when no file uploaded or error */}
        {(uploadStatus === "idle" || uploadStatus === "error") && (
          <div
            className={`${styles.dropZone} ${dragOver ? styles.dropZoneActive : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            onClick={handleUploadClick}
          >
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            <p>Drag &amp; drop your CV here, or <span>browse</span></p>
            <small>PDF, JPG, PNG, WEBP supported</small>
          </div>
        )}

        {/* Error message */}
        {uploadStatus === "error" && errorMsg && (
          <p style={{ color: "red", marginTop: "0.5rem" }}>❌ {errorMsg}</p>
        )}

        {/* Upload progress */}
        {uploadStatus === "uploading" && (
          <div className={styles.uploadStatus}>
            <div className={styles.spinner} />
            <span>Uploading <strong>{uploadedFile?.name}</strong>…</span>
          </div>
        )}

        {/* Success state */}
        {uploadStatus === "success" && (
          <div className={styles.uploadSuccess}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <span>{uploadedFile?.name || "CV already uploaded"}</span>
            {cvUrl && (
              <a
                href={cvUrl}
                target="_blank"
                rel="noopener noreferrer"
                style={{ marginLeft: "0.5rem", fontSize: "0.8rem" }}
              >
                View
              </a>
            )}
            <button className={styles.removeBtn} onClick={handleRemove} title="Remove file">✕</button>
          </div>
        )}

        <div className={styles.buttons}>
          <button className={styles.btn} onClick={handleUploadClick}>
            {uploadStatus === "success" ? "Change CV" : "Upload CV"}
          </button>
          <button
            className={`${styles.btn} ${uploadStatus !== "success" ? styles.btnDisabled : ""}`}
            disabled={uploadStatus !== "success"}
            title={uploadStatus !== "success" ? "Please upload your CV first" : ""}
          >
            Start the Interview
          </button>
        </div>

      </div>
    </div>
  );
}