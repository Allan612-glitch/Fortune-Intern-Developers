import { GoogleOAuthProvider, useGoogleLogin } from "@react-oauth/google";
import { useState, type FormEvent } from "react";
import { ApiError, apiRequest } from "../services/api";

type Credentials = { password: string } | { google_access_token: string };
type Challenge = { two_factor: "email" | "setup" | "verify"; challenge: string; secret?: string; qr_code?: string };
type Unlocked = { token: string; expires_in: number; recovery_codes?: string[] };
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
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [code, setCode] = useState("");
  const [unlocked, setUnlocked] = useState<Unlocked | null>(null);
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;

  async function send(path: string, body: object) {
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<Challenge | Unlocked>(path, { method: "POST", body: JSON.stringify(body) });
      if ("two_factor" in result) setChallenge(result);
      // The recovery codes are shown once, so wait until they have been saved.
      else if (result.recovery_codes) setUnlocked(result);
      else onUnlock(result.token, result.expires_in);
    } catch (err) {
      if (err instanceof ApiError && err.code === "two_factor_restart") setChallenge(null);
      setError(err instanceof Error ? err.message : "Staff sign-in failed.");
    } finally {
      setBusy(false);
      setPassword("");
      setCode("");
    }
  }

  const submit = (credentials: Credentials) => send("/api/auth/staff-session", credentials);

  function submitCode(event: FormEvent) {
    event.preventDefault();
    void send("/api/auth/staff-session/two-factor", { challenge: challenge?.challenge, code });
  }

  function submitPassword(event: FormEvent) {
    event.preventDefault();
    void submit({ password });
  }

  if (unlocked?.recovery_codes) return <main className="grid min-h-screen place-items-center bg-cream p-4">
    <section className="grid w-full max-w-sm gap-4 rounded-xl border border-border bg-white p-5">
      <h1 className="text-xl font-bold">Save your recovery codes</h1>
      <p className="text-sm text-muted-foreground">If you lose your phone, one of these codes lets you connect a new one. Each works once. Keep them somewhere safe: they will not be shown again.</p>
      <ul className="grid grid-cols-2 gap-2 rounded-lg border border-border p-3 font-mono text-sm">
        {unlocked.recovery_codes.map(value => <li key={value}>{value}</li>)}
      </ul>
      <button type="button" onClick={() => onUnlock(unlocked.token, unlocked.expires_in)}
        className="rounded-lg bg-primary p-3 font-semibold text-white">I have saved them</button>
    </section>
  </main>;

  if (challenge) return <main className="grid min-h-screen place-items-center bg-cream p-4">
    <form onSubmit={submitCode} className="grid w-full max-w-sm gap-4 rounded-xl border border-border bg-white p-5">
      <h1 className="text-xl font-bold">{challenge.two_factor === "setup" ? "Set up two-step sign-in" : challenge.two_factor === "email" ? "Check your email" : "Enter your code"}</h1>
      {challenge.two_factor === "setup" ? <>
        <p className="text-sm text-muted-foreground">Administrators need an authenticator app, such as Google Authenticator. Scan this picture with the app, then type the 6-digit code it shows.</p>
        <img src={challenge.qr_code} alt="QR code for your authenticator app" className="mx-auto h-48 w-48" />
        <p className="text-sm text-muted-foreground">Cannot scan it? Type this key into the app:
          <span className="mt-1 block break-all font-mono text-foreground">{challenge.secret}</span></p>
      </> : challenge.two_factor === "email" ? <p className="text-sm text-muted-foreground">Before you connect an authenticator app, type the 6-digit code we sent to your email. It expires in 10 minutes.</p>
        : <p className="text-sm text-muted-foreground">Open your authenticator app and type the 6-digit code. Lost your phone? Type a recovery code instead.</p>}
      <label className="grid gap-1">Code
        <input key={challenge.challenge} type="text" autoComplete="one-time-code" autoCapitalize="none" spellCheck={false}
          inputMode={challenge.two_factor === "verify" ? "text" : "numeric"} autoFocus required minLength={6} maxLength={32}
          value={code} onChange={event => setCode(event.target.value)} className="rounded-lg border border-border p-3" />
      </label>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      <button disabled={busy} className="rounded-lg bg-primary p-3 font-semibold text-white">Continue</button>
      <button type="button" onClick={onCancel} className="p-2 text-sm text-primary">Back to Student Portal</button>
    </form>
  </main>;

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
