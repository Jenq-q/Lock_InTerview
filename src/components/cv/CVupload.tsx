"use client";

import React, { useState, useEffect, useRef } from "react";
import { uploadCV, deleteCV, getCV } from "../../lib/supabse/storage";

type CVState = {
  url: string;
  type: string;
} | null;

export default function CVUpload() {
  const [cv, setCv] = useState<CVState>(null);
  const [uploading, setUploading] = useState<boolean>(false);
  const [error, setError] = useState<string>("");
  const [success, setSuccess] = useState<string>("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Load existing CV on mount
  useEffect(() => {
    const loadCV = async () => {
      try {
        const existing = await getCV();
        if (existing) setCv(existing);
      } catch (err) {
        // No CV found, that's fine
      }
    };
    loadCV();
  }, []);

  const resetMessages = () => {
    setError("");
    setSuccess("");
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    resetMessages();

    try {
      const result = await uploadCV(file);
      setCv(result);
      setSuccess("CV uploaded successfully!");
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Upload failed. Please try again.");
      }
    } finally {
      setUploading(false);
      // Reset file input so same file can be re-uploaded
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDelete = async () => {
    resetMessages();
    try {
      await deleteCV();
      setCv(null);
      setSuccess("CV deleted successfully!");
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Delete failed. Please try again.");
      }
    }
  };

  const renderPreview = () => {
    if (!cv) return null;

    if (cv.type === "application/pdf") {
      return (
        <div style={{ marginTop: "1rem" }}>
          <p>📄 PDF Resume uploaded</p>
          <a
            href={cv.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            Click to view PDF
          </a>
        </div>
      );
    }

    // PNG or JPEG
    return (
      <div style={{ marginTop: "1rem" }}>
        <img
          src={cv.url}
          alt="CV Preview"
          style={{
            maxWidth: "100%",
            maxHeight: "500px",
            borderRadius: "8px",
            border: "1px solid #e2e8f0",
          }}
        />
      </div>
    );
  };

  return (
    <div>
      <h2>CV / Resume</h2>
      <p style={{ color: "#718096", fontSize: "0.875rem" }}>
        Accepted formats: PDF, PNG, JPEG · Max size: 5MB
      </p>

      {/* Upload Button */}
      <div style={{ marginTop: "1rem" }}>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg"
          onChange={handleUpload}
          disabled={uploading}
          style={{ display: "none" }}
          id="cv-upload-input"
        />
        <label htmlFor="cv-upload-input">
          <button
            type="button"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
          >
            {uploading ? "Uploading..." : cv ? "Replace CV" : "Upload CV"}
          </button>
        </label>

        {/* Delete Button — only show if CV exists */}
        {cv && !uploading && (
          <button
            type="button"
            onClick={handleDelete}
            style={{ marginLeft: "1rem", color: "red" }}
          >
            Delete CV
          </button>
        )}
      </div>
      {error && (
        <p style={{ color: "red", marginTop: "0.5rem" }}>
          {error}
        </p>
      )}
      {success && (
        <p style={{ color: "green", marginTop: "0.5rem" }}>
          ✅ {success}
        </p>
      )}

      {renderPreview()}
    </div>
  );
}