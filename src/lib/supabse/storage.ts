import { createClient } from "./client";

const ALLOWED_TYPES = ["application/pdf", "image/png", "image/jpeg", "image/jpg"];
const MAX_SIZE = 5 * 1024 * 1024; // 5MB

const getFileExtension = (mimeType: string): string => {
  const map: Record<string, string> = {
    "application/pdf": "pdf",
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
  };
  return map[mimeType] ?? "bin";
};

export const uploadCV = async (file: File): Promise<{ url: string; type: string }> => {
  if (!ALLOWED_TYPES.includes(file.type)) {
    throw new Error("Only PDF, PNG, or JPEG files are allowed");
  }

  if (file.size > MAX_SIZE) {
    throw new Error("File size must be less than 5MB");
  }

  const supabase = createClient();

  const { data: { user }, error: authError } = await supabase.auth.getUser();
  if (authError || !user) throw new Error("Not authenticated");

  const ext = getFileExtension(file.type);
  const filePath = `${user.id}/resume.${ext}`;

  const { error: uploadError } = await supabase.storage
    .from("cvs")
    .upload(filePath, file, { upsert: true });

  if (uploadError) throw new Error(uploadError.message);

  const { data: signedData, error: signedError } = await supabase.storage
    .from("cvs")
    .createSignedUrl(filePath, 60 * 60); // 1 hour expiry

  if (signedError || !signedData) throw new Error("Could not generate file URL");

  const { error: profileError } = await supabase
    .from("profiles")
    .update({ cv_url: signedData.signedUrl, cv_type: file.type })
    .eq("id", user.id);

  if (profileError) throw new Error(profileError.message);

  return { url: signedData.signedUrl, type: file.type };
};

export const deleteCV = async (): Promise<void> => {
  const supabase = createClient();

  const { data: { user }, error: authError } = await supabase.auth.getUser();
  if (authError || !user) throw new Error("Not authenticated");

  const { data: profile, error: profileFetchError } = await supabase
    .from("profiles")
    .select("cv_type")
    .eq("id", user.id)
    .single();

  if (profileFetchError || !profile) throw new Error("Could not fetch profile");

  const ext = getFileExtension(profile.cv_type ?? "");
  const filePath = `${user.id}/resume.${ext}`;

  const { error: deleteError } = await supabase.storage
    .from("cvs")
    .remove([filePath]);

  if (deleteError) throw new Error(deleteError.message);

  const { error: profileError } = await supabase
    .from("profiles")
    .update({ cv_url: null, cv_type: null })
    .eq("id", user.id);

  if (profileError) throw new Error(profileError.message);
};

export const getCV = async (): Promise<{ url: string; type: string } | null> => {
  const supabase = createClient();

  const { data: { user }, error: authError } = await supabase.auth.getUser();
  if (authError || !user) throw new Error("Not authenticated");

  const { data: profile, error } = await supabase
    .from("profiles")
    .select("cv_type")
    .eq("id", user.id)
    .single();

  if (error || !profile?.cv_type) return null;

  const ext = getFileExtension(profile.cv_type);
  const filePath = `${user.id}/resume.${ext}`;

  const { data: signedData, error: signedError } = await supabase.storage
    .from("cvs")
    .createSignedUrl(filePath, 60 * 60);

  if (signedError || !signedData) return null;

  return { url: signedData.signedUrl, type: profile.cv_type };
};