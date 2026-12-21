import { GoogleOAuthProvider, useGoogleLogin } from "@react-oauth/google";
import { useState, type FormEvent } from "react";
import { apiRequest } from "../services/api";

type Credentials = { password: string } | { google_access_token: string };
type Props = {
  onUnlock: (token: string, expiresIn: number) => void;
  onCancel: () => void;
};

function StaffGoogleSignIn({ submit, busy, onError }: {
  submit: (credentials: Credentials) => void;
  busy: boolean;
  onError: () => void;
}) {
  const login = useGoogleLogin({
    scope: "openid email profile",
    prompt: "select_account",
    onSuccess: value => submit({ google_access_token: value.access_token }),
    onError,
  });
  return <button type="button" disabled={busy} onClick={() => login()} className="rounded-lg border border-border p-3">
    Continue with Google
  </button>;
}

export default function StaffSessionPage({ onUnlock, onCancel }: Props) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;

  async function submit(credentials: Credentials) {
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<{ token: string; expires_in: number }>("/api/auth/staff-session", {
        method: "POST", body: JSON.stringify(credentials),
      });
      onUnlock(result.token, result.expires_in);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Staff sign-in failed.");
    } finally {
      setBusy(false);
      setPassword("");
    }
  }

  function submitPassword(event: FormEvent) {
    event.preventDefault();
    void submit({ password });
  }

  return <main className="grid min-h-screen place-items-center bg-cream p-4">
    <form onSubmit={submitPassword} className="grid w-full max-w-sm gap-4 rounded-xl border border-border bg-white p-5">
      <h1 className="text-xl font-bold">Staff sign-in</h1>
      <p className="text-sm text-muted-foreground">Confirm your account to open the staff workspace.</p>
      <label className="grid gap-1">Password
        <input type="password" autoComplete="current-password" required maxLength={256}
          value={password} onChange={event => setPassword(event.target.value)} className="rounded-lg border border-border p-3" />
      </label>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      <button disabled={busy} className="rounded-lg bg-primary p-3 font-semibold text-white">Enter staff workspace</button>
      {clientId && <GoogleOAuthProvider clientId={clientId}>
        <StaffGoogleSignIn busy={busy} submit={credentials => void submit(credentials)} onError={() => setError("Google sign-in failed.")} />
      </GoogleOAuthProvider>}
      <button type="button" onClick={onCancel} className="p-2 text-sm text-primary">Back to Student Portal</button>
    </form>
  </main>;
}
