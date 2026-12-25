import type { CareerPreferences } from "./opportunities";
import { ApiError, apiBlob, apiRequest, photoSource, setAccessToken } from "./api";

export interface ApiUser {
  id: string;
  name: string;
  email: string;
  is_admin: boolean;
  staff_permissions: string[];
}

interface TokenResponse {
  access_token: string;
  token_type: string;
  user: ApiUser;
  device_token?: string;
}

const trustedDeviceStorageKey = "fortune-intern-trusted-device";

function saveDeviceToken(token: string | undefined) {
  if (token) localStorage.setItem(trustedDeviceStorageKey, token);
}

export interface ProfileData {
  career?: CareerPreferences;
  student_index_number?: string | null;
  bio: string | null;
  profile_picture: string | null;
  major: string | null;
  graduation_year: number | null;
  university: string | null;
  course: string | null;
  year_of_study: number | null;
  skills: string | null;
  experience: ProfileExperience[];
  cgpa: number | null;
  cgpa_scale: number | null;
  phone_number: string | null;
  location: string | null;
  email_notifications: boolean;
  sms_notifications: boolean;
  opportunity_alerts: boolean;
}

export interface ProfileExperience {
  role: string;
  organization: string;
  period: string;
  description: string;
}

export interface ProfileDocument {
  id: string;
  filename: string;
  content_type: string | null;
  file_size: number;
  created_at: string;
}

export async function login(
  email: string,
  password: string,
  captchaToken?: string,
  rememberMe = false,
) {
  const result = await apiRequest<TokenResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({
      email,
      password,
      remember_me: rememberMe,
      captcha_token: captchaToken,
      trusted_device_token: localStorage.getItem(trustedDeviceStorageKey),
    }),
  });
  setAccessToken(result.access_token, rememberMe);
  saveDeviceToken(result.device_token);
  return result.user;
}

// accessToken comes from our own Google button (useGoogleLogin).
export async function loginWithGoogle(
  accessToken: string,
  termsAccepted = false,
  privacyAccepted = false,
  rememberMe = false,
) {
  const result = await apiRequest<TokenResponse>("/api/auth/google", {
    method: "POST",
    body: JSON.stringify({
      access_token: accessToken,
      terms_accepted: termsAccepted,
      privacy_accepted: privacyAccepted,
      remember_me: rememberMe,
    }),
  });
  setAccessToken(result.access_token, rememberMe);
  saveDeviceToken(result.device_token);
  return result.user;
}

export function register(
  name: string,
  email: string,
  password: string,
  captchaToken?: string,
  termsAccepted = false,
  privacyAccepted = false,
) {
  return apiRequest<{ message: string; email: string }>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({
      name,
      email,
      password,
      captcha_token: captchaToken,
      terms_accepted: termsAccepted,
      privacy_accepted: privacyAccepted,
    }),
  });
}

export function resendVerification(email: string) {
  return apiRequest<{ message: string }>("/api/auth/resend-verification", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function verifyEmail(email: string, code: string) {
  const result = await apiRequest<TokenResponse>("/api/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ email, code }),
  });
  setAccessToken(result.access_token);
  saveDeviceToken(result.device_token);
  return result.user;
}

export function getCurrentUser() {
  return apiRequest<ApiUser>("/api/auth/me");
}

export function logout() {
  return apiRequest<void>("/api/auth/logout", { method: "POST" });
}

export function deleteAccount(confirmation: string) {
  return apiRequest<void>("/api/auth/me", {
    method: "DELETE",
    body: JSON.stringify({ confirmation }),
  });
}

async function profileRequest(path: string, init?: RequestInit) {
  const profile = await apiRequest<ProfileData>(path, init);
  return { ...profile, profile_picture: photoSource(profile.profile_picture) };
}

export function getProfile() {
  return profileRequest("/api/profile");
}

/** The profile right after signing in. The account works without it, so a busy server must not undo the sign-in. */
export async function getProfileAfterSignIn(): Promise<Partial<ProfileData>> {
  try {
    return await getProfile();
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) throw error;
    console.error("Unable to load the profile after sign-in.", error);
    return {};
  }
}

export function updateProfile(profile: Partial<ProfileData>) {
  return profileRequest("/api/profile", {
    method: "PUT",
    body: JSON.stringify(profile),
  });
}

export function listProfileDocuments() {
  return apiRequest<ProfileDocument[]>("/api/profile/documents");
}

export function uploadProfileDocument(file: File) {
  const body = new FormData();
  body.append("file", file);
  return apiRequest<ProfileDocument>("/api/profile/documents", {
    method: "POST",
    body,
  });
}

export function downloadProfileDocument(id: string) {
  return apiBlob(`/api/profile/documents/${id}/download`);
}

export function deleteProfileDocument(id: string) {
  return apiRequest<void>(`/api/profile/documents/${id}`, { method: "DELETE" });
}

export const staffInviteStorageKey = "fin:staff-invitation";
export const profilePhotoUpdatedEvent = "fin:profile-photo-updated";

export async function uploadProfilePhoto(file: File) {
  const body = new FormData();
  body.append("file", file);
  const profile = await profileRequest("/api/profile/photo", { method: "PUT", body });
  window.dispatchEvent(new CustomEvent(profilePhotoUpdatedEvent, { detail: profile.profile_picture }));
  return profile;
}
