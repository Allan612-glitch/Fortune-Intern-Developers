import { useState, useRef, useEffect } from "react";
import { useLocation } from "react-router-dom";
import { useGoogleLogin } from "@react-oauth/google";
import type { AppUser } from "../App";
import { ApiError } from "../services/api";
import { requestForgotPassword } from "../services/authNotifications";
import { getProfileAfterSignIn, login, loginWithGoogle, register, resendVerification, updateProfile, verifyEmail } from "../services/auth";
import Field, { ErrorMsg } from "../components/ui/Field";
import Spinner from "../components/ui/Spinner";
import TurnstileChallenge from "../components/TurnstileChallenge";
import { ghanaUniversities } from "../constants/universities";

const isValidEmail = (email: string) =>
  /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
const isValidPassword = (pw: string) => pw.length >= 8;

interface AuthPageProps {
  initialMode?: "login" | "register";
  onBack?: () => void;
  onModeChange?: (mode: "login" | "register") => void;
  onLogin: (user: AppUser, programId?: string | null) => void;
  onRegister: (user: AppUser) => void;
  showOTP: boolean;
  onOTPVerified: (programId?: string | null) => void;
  pendingEmail: string;
  onForgotPassword?: () => void;
}

export default function AuthPage({
  initialMode = "login",
  onBack,
  onModeChange,
  onLogin,
  onRegister,
  showOTP,
  onOTPVerified,
  pendingEmail,
  onForgotPassword,
}: AuthPageProps) {
  const location = useLocation();
  const [localMode, setLocalMode] = useState<"login" | "register">(initialMode);
  const mode = onModeChange ? initialMode : localMode;
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    confirmPassword: "",
    school: "",
    otherSchool: "",
    major: "",
    industry: "",
    userType: "student" as const,
  });
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [policiesAccepted, setPoliciesAccepted] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [loading, setLoading] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [recoveryOpen, setRecoveryOpen] = useState(false);
  const [captchaRequired, setCaptchaRequired] = useState(false);
  const [captchaToken, setCaptchaToken] = useState("");
  const [captchaWidgetKey, setCaptchaWidgetKey] = useState(0);
  const googleClientConfigured = Boolean(import.meta.env.VITE_GOOGLE_CLIENT_ID?.trim());
  const turnstileSiteKey = import.meta.env.VITE_TURNSTILE_SITE_KEY?.trim() ?? "";

  useEffect(() => {
    setForm({
      name: "",
      email: "",
      password: "",
      confirmPassword: "",
      school: "",
      otherSchool: "",
      major: "",
      industry: "",
      userType: "student",
    });
    setTouched({});
    setPoliciesAccepted(false);
    setRememberMe(false);
    setLoading(false);
    setSubmitError("");
    setRecoveryOpen(false);
    setCaptchaRequired(false);
    setCaptchaToken("");
    setCaptchaWidgetKey(0);
  }, [initialMode]);

  const set = (k: keyof typeof form, v: string) => {
    setForm((p) => ({ ...p, [k]: v }));
    setSubmitError("");
  };
  const touch = (k: string) => setTouched((p) => ({ ...p, [k]: true }));

  const errors: Record<string, string> = {};
  if ((touched.email || submitError) && form.email && !isValidEmail(form.email))
    errors.email = "Invalid email address";
  if ((touched.email || submitError) && !form.email)
    errors.email = "Email is required";
  if ((touched.password || submitError) && !form.password)
    errors.password = "Password is required";
  if (
    (touched.password || submitError) &&
    form.password &&
    !isValidPassword(form.password)
  )
    errors.password = "Password must be at least 8 characters";
  if (mode === "register") {
    if ((touched.name || submitError) && !form.name)
      errors.name = "Full name is required";
    if (
      (touched.school || submitError) &&
      form.userType === "student" &&
      !form.school
    )
      errors.school = "Please select your university";
    if (
      (touched.otherSchool || submitError) &&
      form.userType === "student" &&
      form.school === "Other" &&
      !form.otherSchool.trim()
    )
      errors.otherSchool = "Please enter your university or institution";
    if ((touched.confirmPassword || submitError) && !form.confirmPassword)
      errors.confirmPassword = "Please confirm your password";
    if (
      (touched.confirmPassword || submitError) &&
      form.confirmPassword &&
      form.confirmPassword !== form.password
    )
      errors.confirmPassword = "Passwords do not match";
  }

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched({ email: true, password: true });
    setSubmitError("");
    if (
      !form.email ||
      !isValidEmail(form.email) ||
      !form.password ||
      !isValidPassword(form.password)
    )
      return;
    setLoading(true);
    try {
      const account = await login(
        form.email.trim(),
        form.password,
        captchaToken || undefined,
        rememberMe,
      );
      const profile = await getProfileAfterSignIn();
      onLogin(
        {
          name: account.name,
          email: account.email,
          school: profile.university || "",
          major: profile.major || profile.course || "",
          avatar: account.name
            .split(" ")
            .map((part) => part[0])
            .join("")
            .toUpperCase()
            .slice(0, 2),
          profilePhotoUrl: profile.profile_picture,
          isAdmin: account.is_admin,
          staffPermissions: account.staff_permissions,
          verified: true,
          role: "student",
        },
        new URLSearchParams(location.search).get("program"),
      );
    } catch (error) {
      if (
        error instanceof ApiError &&
        (error.code === "captcha_required" || error.code === "captcha_invalid")
      ) {
        setCaptchaRequired(true);
        setCaptchaToken("");
        setCaptchaWidgetKey((key) => key + 1);
        setSubmitError(error.code === "captcha_invalid" ? error.message : "");
        return;
      }
      setSubmitError(error instanceof Error ? error.message : "Unable to sign in.");
    } finally {
      if (captchaToken) {
        setCaptchaToken("");
        setCaptchaWidgetKey((key) => key + 1);
      }
      setLoading(false);
    }
  };

  const handleGoogleSuccess = async (accessToken: string) => {
    setLoading(true);
    setSubmitError("");
    try {
      const account = await loginWithGoogle(
        accessToken,
        mode === "register" && policiesAccepted,
        mode === "register" && policiesAccepted,
        mode === "login" && rememberMe,
      );
      const profile = await getProfileAfterSignIn();
      if (mode === "register") {
        const resolvedSchool = form.school === "Other" ? form.otherSchool.trim() : form.school;
        // The account exists by now, so a failure here must not look like a failed sign-up.
        await updateProfile({ university: resolvedSchool, major: form.major }).catch((profileError: unknown) => {
          console.error("Unable to save the university after sign-up.", profileError);
        });
        profile.university = resolvedSchool;
        profile.major = form.major;
      }
      onLogin({
        name: account.name,
        email: account.email,
        school: profile.university || "",
        major: profile.major || profile.course || "",
        avatar: account.name
          .split(" ")
          .map((part) => part[0])
          .join("")
          .toUpperCase()
          .slice(0, 2),
        profilePhotoUrl: profile.profile_picture,
        isAdmin: account.is_admin,
          staffPermissions: account.staff_permissions,
        verified: true,
        role: "student",
      });
    } catch (error) {
      setSubmitError(error instanceof Error ? error.message : "Unable to sign in with Google.");
    } finally {
      setLoading(false);
    }
  };

  // Our own Google button: opens Google's account picker in a popup, no Google iframe on the page.
  const openGooglePopup = useGoogleLogin({
    scope: "openid email profile",
    onSuccess: (tokenResponse) => void handleGoogleSuccess(tokenResponse.access_token),
    onError: () => setSubmitError("Google sign-in failed. Please try again."),
    onNonOAuthError: (error) => {
      if (error.type !== "popup_closed") setSubmitError("Google sign-in failed. Please try again.");
    },
  });

  const handleGoogleClick = () => {
    if (mode === "register" && (!form.school || (form.school === "Other" && !form.otherSchool.trim()))) {
      touch("school");
      if (form.school === "Other") touch("otherSchool");
      setSubmitError(
        form.school === "Other"
          ? "Enter your university or institution before signing up with Google."
          : "Select your university before signing up with Google.",
      );
      return;
    }
    if (mode === "register" && !policiesAccepted) {
      setSubmitError("Accept the Terms and Conditions and Privacy Policy to create an account.");
      return;
    }
    setSubmitError("");
    openGooglePopup();
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched({
      name: true,
      email: true,
      password: true,
      confirmPassword: true,
      school: true,
      otherSchool: true,
      industry: true,
    });
    const resolvedSchool = form.school === "Other" ? form.otherSchool.trim() : form.school;
    if (
      !form.name ||
      !form.email ||
      !isValidEmail(form.email) ||
      !form.password ||
      !isValidPassword(form.password) ||
      form.confirmPassword !== form.password ||
      !resolvedSchool
    )
      return;
    if (!policiesAccepted) {
      setSubmitError("Accept the Terms and Conditions and Privacy Policy to create an account.");
      return;
    }
    setLoading(true);
    try {
      await register(
        form.name.trim(),
        form.email.trim(),
        form.password,
        captchaToken || undefined,
        true,
        true,
      );
      onRegister({
      name: form.name,
      email: form.email,
      school: resolvedSchool || "N/A",
      major: form.major || "General",
      avatar: form.name
        .split(" ")
        .map((n) => n[0])
        .join("")
        .toUpperCase()
        .slice(0, 2),
      isAdmin: false,
      verified: false,
      role: "student",
      });
    } catch (error) {
      if (error instanceof ApiError && (error.code === "captcha_required" || error.code === "captcha_invalid")) {
        setCaptchaRequired(true);
        setCaptchaToken("");
        setCaptchaWidgetKey((key) => key + 1);
        setSubmitError(error.code === "captcha_invalid" ? error.message : "");
        return;
      }
      setSubmitError(error instanceof Error ? error.message : "Unable to create your account.");
    } finally {
      if (captchaToken) {
        setCaptchaToken("");
        setCaptchaWidgetKey((key) => key + 1);
      }
      setLoading(false);
    }
  };

  const switchMode = (m: "login" | "register") => {
    setTouched({});
    setSubmitError("");
    setPoliciesAccepted(false);
    setForm({
      name: "",
      email: "",
      password: "",
      confirmPassword: "",
      school: "",
      otherSchool: "",
      major: "",
      industry: "",
      userType: "student",
    });
    setCaptchaRequired(false);
    setCaptchaToken("");
    setCaptchaWidgetKey((key) => key + 1);
    if (onModeChange) {
      onModeChange(m);
      return;
    }
    setLocalMode(m);
  };

  return (
    <div className="auth-scene min-h-screen bg-surface flex items-center justify-center">
      {onBack && (
        <button
          onClick={onBack}
          className="fixed top-4 left-4 z-40 inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-white/90 border border-border shadow-sm text-xs font-semibold text-primary hover:bg-white transition-colors"
        >
          <span aria-hidden="true">←</span> Back to home
        </button>
      )}
      <div className="w-full flex items-center justify-center px-4 py-20 sm:px-6">
        <div className="w-full max-w-md">
          <div className="text-center mb-6">
            <p className="text-xs uppercase tracking-[0.18em] font-bold text-[var(--gold-text)]">
              Student Portal
            </p>
            <p className="text-sm text-muted-foreground mt-2">
              Choose Sign In if you already have an account, or Sign Up to
              create one.
            </p>
          </div>
          {/* Tab toggle */}
          <div className="flex bg-white border border-border rounded-2xl p-1.5 mb-8 shadow-sm">
            {(["login", "register"] as const).map((m) => (
              <button
                key={m}
                onClick={() => switchMode(m)}
                className={`flex-1 py-2.5 rounded-xl text-sm font-semibold transition-all ${mode === m ? "text-white shadow-md" : "text-muted-foreground hover:text-foreground"}`}
                style={
                  mode === m
                    ? {
                        background: "linear-gradient(135deg, #2D3561, #3d4a8a)",
                      }
                    : {}
                }
              >
                {m === "login" ? "Sign In" : "Sign Up"}
              </button>
            ))}
          </div>

          <div className="auth-panel bg-white rounded-2xl border border-border shadow-sm p-8">
            <h2
              className="text-2xl font-bold mb-1"
              style={{
                fontFamily: "Inter, sans-serif",
                color: "var(--foreground)",
              }}
            >
              {mode === "login"
                ? "Welcome back to the Student Portal"
                : "Create Student Account"}
            </h2>
            <p className="text-sm text-muted-foreground mb-6">
              {mode === "login"
                ? "Sign in to access your internship dashboard."
                : "Create your account to start applying."}
            </p>

            {mode === "login" ? (
              <form onSubmit={handleLogin} className="space-y-5" noValidate>
                <Field
                  label=" Email"
                  type="email"
                  value={form.email}
                  onChange={(v) => set("email", v)}
                  onBlur={() => touch("email")}
                  placeholder="you@email.com"
                  error={errors.email}
                  icon={
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={1.8}
                      d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
                    />
                  }
                />
                <Field
                  label="Password"
                  type="password"
                  value={form.password}
                  onChange={(v) => set("password", v)}
                  onBlur={() => touch("password")}
                  placeholder="••••••••"
                  error={errors.password}
                  icon={
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={1.8}
                      d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"
                    />
                  }
                />

                {captchaRequired && (
                  <div className="space-y-2">
                    {turnstileSiteKey ? (
                      <>
                        <p className="text-xs text-muted-foreground">
                          Please complete this security check to continue signing in.
                        </p>
                        <TurnstileChallenge
                          key={captchaWidgetKey}
                          siteKey={turnstileSiteKey}
                          onToken={(token) => {
                            setCaptchaToken(token);
                            if (token) setSubmitError("");
                          }}
                        />
                      </>
                    ) : (
                      <p className="text-red-500 text-xs" role="alert">
                        Login security verification is not configured. Please contact support.
                      </p>
                    )}
                  </div>
                )}

                <div className="flex items-center justify-between">
                  <label htmlFor="remember-me" className="flex items-center gap-2 cursor-pointer">
                    <input
                      id="remember-me"
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(event) => setRememberMe(event.target.checked)}
                      className="rounded border-border"
                    />
                    <span className="text-xs text-muted-foreground">
                      Remember me
                    </span>
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      onForgotPassword
                        ? onForgotPassword()
                        : setRecoveryOpen(true)
                    }
                    className="text-xs font-semibold text-primary hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>

                {submitError && (
                  <p className="text-red-500 text-xs">{submitError}</p>
                )}

                <button
                  type="submit"
                  disabled={loading || (captchaRequired && !captchaToken)}
                  className="w-full py-3.5 rounded-xl text-white font-semibold text-sm hover:opacity-90 transition-all disabled:opacity-60 shadow-md"
                  style={{
                    background: "linear-gradient(135deg, #2D3561, #3d4a8a)",
                  }}
                >
                  {loading ? (
                    <span className="flex items-center justify-center gap-2">
                      <Spinner />
                      Signing in...
                    </span>
                  ) : (
                    "Sign In"
                  )}
                </button>
              </form>
            ) : (
              <form onSubmit={handleRegister} className="space-y-4" noValidate>
                <Field
                  label="Full Name"
                  value={form.name}
                  onChange={(v) => set("name", v)}
                  onBlur={() => touch("name")}
                  placeholder="Kwame Asante"
                  error={errors.name}
                  icon={
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={1.8}
                      d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"
                    />
                  }
                />

                <Field
                  label="Email address"
                  type="email"
                  value={form.email}
                  onChange={(v) => set("email", v)}
                  onBlur={() => touch("email")}
                  placeholder="you@email.com"
                  error={errors.email}
                  icon={
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={1.8}
                      d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
                    />
                  }
                />

                {form.userType === "student" && (
                  <div>
                    <label
                      className="block text-xs font-semibold mb-1.5"
                      style={{ color: "var(--foreground)" }}
                    >
                      University
                    </label>
                    <select
                      value={form.school}
                      onChange={(e) => set("school", e.target.value)}
                      onBlur={() => touch("school")}
                      className={`w-full px-4 py-3 rounded-xl border text-sm focus:outline-none focus:ring-2 bg-muted/30 transition-colors ${errors.school ? "border-red-400 bg-red-50" : "border-border"}`}
                    >
                      <option value="">Select your university</option>
                      {ghanaUniversities.map((u) => (
                        <option key={u}>{u}</option>
                      ))}
                    </select>
                    {errors.school && <ErrorMsg msg={errors.school} />}
                    {form.school === "Other" && (
                      <div className="mt-3">
                        <label
                          htmlFor="register-other-school"
                          className="block text-xs font-semibold mb-1.5"
                          style={{ color: "var(--foreground)" }}
                        >
                          Name of your university or institution
                        </label>
                        <input
                          id="register-other-school"
                          type="text"
                          value={form.otherSchool}
                          onChange={(e) => set("otherSchool", e.target.value)}
                          onBlur={() => touch("otherSchool")}
                          placeholder="Type your university or institution"
                          className={`w-full px-4 py-3 rounded-xl border text-sm focus:outline-none focus:ring-2 bg-muted/30 transition-colors ${errors.otherSchool ? "border-red-400 bg-red-50" : "border-border"}`}
                        />
                        {errors.otherSchool && <ErrorMsg msg={errors.otherSchool} />}
                      </div>
                    )}
                  </div>
                )}

                {form.userType === "student" && (
                  <Field
                    label="Programme / Major"
                    value={form.major}
                    onChange={(v) => set("major", v)}
                    placeholder="e.g. Computer Science"
                    icon={
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={1.8}
                        d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"
                      />
                    }
                  />
                )}

                <Field
                  label="Password"
                  type="password"
                  value={form.password}
                  onChange={(v) => set("password", v)}
                  onBlur={() => touch("password")}
                  placeholder="Min. 8 characters"
                  error={errors.password}
                  icon={
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={1.8}
                      d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"
                    />
                  }
                />

                <Field
                  label="Confirm password"
                  type="password"
                  value={form.confirmPassword}
                  onChange={(v) => set("confirmPassword", v)}
                  onBlur={() => touch("confirmPassword")}
                  placeholder="Re-enter your password"
                  error={errors.confirmPassword}
                  icon={
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={1.8}
                      d="M9 12l2 2 4-4m3 1V7a6 6 0 10-12 0v4m0 0H5a2 2 0 00-2 2v6a2 2 0 002 2h14a2 2 0 002-2v-6a2 2 0 00-2-2H6z"
                    />
                  }
                />

                <label className="flex items-start gap-2 text-xs text-muted-foreground leading-relaxed">
                  <input
                    type="checkbox"
                    checked={policiesAccepted}
                    onChange={(event) => {
                      setPoliciesAccepted(event.target.checked);
                      setSubmitError("");
                    }}
                    className="mt-0.5"
                  />
                  <span>
                    I agree to the{" "}
                    <a href="/terms" target="_blank" rel="noreferrer" className="underline">
                      Terms and Conditions
                    </a>{" "}
                    and{" "}
                    <a href="/privacy-policy" target="_blank" rel="noreferrer" className="underline">
                      Privacy Policy
                    </a>
                    .
                  </span>
                </label>

                {captchaRequired && (
                  <div className="space-y-2">
                    {turnstileSiteKey ? (
                      <>
                        <p className="text-xs text-muted-foreground">
                          Please complete this security check to continue signing up.
                        </p>
                        <TurnstileChallenge
                          key={captchaWidgetKey}
                          siteKey={turnstileSiteKey}
                          onToken={(token) => {
                            setCaptchaToken(token);
                            if (token) setSubmitError("");
                          }}
                        />
                      </>
                    ) : (
                      <p className="text-red-500 text-xs" role="alert">
                        Signup security verification is not configured. Please contact support.
                      </p>
                    )}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading || (captchaRequired && !captchaToken)}
                  className="w-full py-3.5 rounded-xl text-white font-semibold text-sm hover:opacity-90 transition-all disabled:opacity-60 shadow-md mt-2"
                  style={{
                    background: "linear-gradient(135deg, #2D3561, #3d4a8a)",
                  }}
                >
                  {loading ? (
                    <span className="flex items-center justify-center gap-2">
                      <Spinner />
                      Creating account...
                    </span>
                  ) : (
                    "Create Account"
                  )}
                </button>

                <p className="text-[11px] text-muted-foreground text-center">
                  A 6-digit verification code will be sent to your email.
                </p>

                {submitError && (
                  <p className="text-red-500 text-xs">{submitError}</p>
                )}
              </form>
            )}

            <div className="mt-5 space-y-4">
              <div className="relative flex items-center gap-3">
                <div className="flex-1 h-px bg-border" />
                <span className="text-xs text-muted-foreground">or</span>
                <div className="flex-1 h-px bg-border" />
              </div>

              {googleClientConfigured ? (
                <button
                  type="button"
                  onClick={handleGoogleClick}
                  disabled={loading}
                  className="flex min-h-11 w-full items-center justify-center gap-3 rounded-xl border border-border bg-card px-4 text-sm font-semibold text-foreground transition-colors hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <svg className="size-5" viewBox="0 0 48 48" aria-hidden="true">
                    <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
                    <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
                    <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z" />
                    <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
                  </svg>
                  Continue with Google
                </button>
              ) : (
                <p className="text-center text-xs text-muted-foreground">
                  Google sign-in is not configured for this deployment.
                </p>
              )}

              {mode === "login" && (
                <button
                  type="button"
                  onClick={() => switchMode("register")}
                  className="w-full py-3 rounded-xl border-2 border-border text-sm font-semibold text-foreground hover:border-primary hover:bg-secondary transition-all"
                >
                  Sign Up
                </button>
              )}
            </div>
          </div>

          <p className="text-center text-xs text-muted-foreground mt-6">
            © 2026 Fortune Intern Network · Accra, Ghana
          </p>
        </div>
      </div>

      {showOTP && (
        <OTPModal
          email={pendingEmail}
          university={form.school === "Other" ? form.otherSchool.trim() : form.school}
          major={form.major}
          onVerified={() =>
            onOTPVerified(new URLSearchParams(location.search).get("program"))
          }
        />
      )}
      {recoveryOpen && (
        <PasswordRecoveryModal
          initialEmail={form.email}
          onClose={() => setRecoveryOpen(false)}
        />
      )}
    </div>
  );
}

function PasswordRecoveryModal({
  initialEmail,
  onClose,
}: {
  initialEmail: string;
  onClose: () => void;
}) {
  const [email, setEmail] = useState(initialEmail);
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!isValidEmail(email)) return;
    setLoading(true);
    setLoading(true);
    try {
      await requestForgotPassword(email.trim());
      setSent(true);
      setError("");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to request a password reset.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[90] bg-black/55 backdrop-blur-sm p-4 flex items-center justify-center fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="recovery-title"
    >
      <div className="w-full max-w-sm bg-white rounded-3xl border border-border shadow-2xl p-6 slide-in">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[10px] uppercase tracking-widest font-bold text-[var(--gold-text)]">
              Student account
            </p>
            <h2
              id="recovery-title"
              className="font-display text-2xl text-primary mt-2"
            >
              Reset your password
            </h2>
          </div>
          <button
            onClick={onClose}
            className="w-9 h-9 rounded-xl hover:bg-secondary flex items-center justify-center"
            aria-label="Close password recovery"
          >
            <svg
              className="w-5 h-5"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M6 6l12 12M18 6L6 18"
              />
            </svg>
          </button>
        </div>
        {sent ? (
          <div className="mt-5">
            <div className="w-11 h-11 rounded-xl bg-accent/20 text-[var(--gold-text)] flex items-center justify-center">
              <svg
                className="w-5 h-5"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M5 13l4 4L19 7"
                />
              </svg>
            </div>
            <p className="text-sm font-semibold mt-4">Check your email</p>
            <p className="text-xs text-muted-foreground leading-relaxed mt-2">
              Password reset instructions have been requested for{" "}
              <strong>{email}</strong>.
            </p>
            <p className="text-[11px] text-muted-foreground mt-2">
              If you don’t see the email, check your spam or junk folder.
            </p>
            <button
              onClick={onClose}
              className="w-full mt-5 py-3 rounded-xl bg-primary text-white text-sm font-semibold"
            >
              Return to Sign In
            </button>
          </div>
        ) : (
          <form onSubmit={submit} className="mt-5">
            <p className="text-xs text-muted-foreground leading-relaxed mb-4">
              Enter the email associated with your student account.
            </p>
            <Field
              label="Student email"
              type="email"
              value={email}
              onChange={setEmail}
              placeholder="you@university.edu.gh"
            />
            {error && <p className="text-xs text-red-600 mt-2">{error}</p>}
            <button
              type="submit"
              disabled={loading || !isValidEmail(email)}
              className="w-full mt-5 py-3 rounded-xl bg-primary text-white text-sm font-semibold disabled:opacity-50"
            >
              {loading ? "Sending instructions..." : "Send Reset Instructions"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}

/* ── OTP Modal ── */
function OTPModal({
  email,
  university,
  major,
  onVerified,
}: {
  email: string;
  university: string;
  major: string;
  onVerified: () => void;
}) {
  const [otp, setOtp] = useState(["", "", "", "", "", ""]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [resending, setResending] = useState(false);
  const [resendSeconds, setResendSeconds] = useState(60);
  const refs = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => {
    refs.current[0]?.focus();
  }, []);

  useEffect(() => {
    if (resendSeconds === 0) return;
    const timer = window.setInterval(() => {
      setResendSeconds((remaining) => Math.max(0, remaining - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendSeconds]);

  const handleInput = (i: number, val: string) => {
    const digits = val.replace(/\D/g, "");
    if (val && !digits) return;

    if (digits.length > 1) {
      const next = ["", "", "", "", "", ""];
      digits
        .slice(0, 6)
        .split("")
        .forEach((digit, index) => {
          next[index] = digit;
        });
      setOtp(next);
      refs.current[Math.min(digits.length, 5)]?.focus();
      return;
    }

    const next = [...otp];
    next[i] = digits;
    setOtp(next);
    if (digits && i < 5) refs.current[i + 1]?.focus();
  };

  const handleKeyDown = (i: number, e: React.KeyboardEvent) => {
    if (e.key === "Backspace" && !otp[i] && i > 0) refs.current[i - 1]?.focus();
  };

  const handlePaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    e.preventDefault();
    const digits = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
    if (!digits) return;
    const next = ["", "", "", "", "", ""];
    digits.split("").forEach((digit, index) => {
      next[index] = digit;
    });
    setOtp(next);
    refs.current[Math.min(digits.length, 5)]?.focus();
  };

  const handleVerify = async () => {
    const code = otp.join("");
    if (code.length !== 6) {
      setError("Please enter the full 6-digit code.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      await verifyEmail(email, code);
      // The code works only once, so a failure here must not ask for it again.
      await updateProfile({ university, major, course: major }).catch((profileError: unknown) => {
        console.error("Unable to save the university after verification.", profileError);
      });
      onVerified();
    } catch (verificationError) {
      setError(
        verificationError instanceof Error
          ? verificationError.message
          : "Unable to verify this code.",
      );
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setResending(true);
    setError("");
    try {
      await resendVerification(email);
      setOtp(["", "", "", "", "", ""]);
      setResendSeconds(60);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to resend the verification code.");
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm fade-in">
      <div className="bg-white rounded-3xl shadow-2xl w-full max-w-sm p-8 slide-in text-center">
        <div
          className="w-16 h-16 rounded-2xl mx-auto mb-5 flex items-center justify-center"
          style={{ background: "linear-gradient(135deg, #2D3561, #3d4a8a)" }}
        >
          <svg
            className="w-8 h-8 text-white"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={1.8}
              d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
            />
          </svg>
        </div>
        <h2
          className="text-2xl font-bold mb-1"
          style={{ fontFamily: "Inter, sans-serif" }}
        >
          Verify your email
        </h2>
        <p className="text-sm text-muted-foreground mb-6">
          We sent a 6-digit code to
          <br />
          <span className="font-semibold text-foreground">{email}</span>
        </p>
        <p className="text-[11px] text-muted-foreground -mt-4 mb-4">
          If it doesn’t arrive, check your spam or junk folder.
        </p>

        <div className="flex justify-center gap-2 mb-4">
          {otp.map((v, i) => (
            <input
              key={i}
              ref={(el) => {
                refs.current[i] = el;
              }}
              value={v}
              onChange={(e) => handleInput(i, e.target.value)}
              onKeyDown={(e) => handleKeyDown(i, e)}
              onPaste={handlePaste}
              className="otp-input"
              maxLength={i === 0 ? 6 : 1}
              autoComplete={i === 0 ? "one-time-code" : "off"}
              inputMode="numeric"
              style={{ borderColor: v ? "var(--ring)" : undefined }}
            />
          ))}
        </div>

        {error && (
          <p className="flex items-center justify-center gap-1 text-xs font-medium text-red-500 mb-3 slide-in">
            <svg
              className="w-3.5 h-3.5"
              fill="currentColor"
              viewBox="0 0 20 20"
            >
              <path
                fillRule="evenodd"
                d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z"
                clipRule="evenodd"
              />
            </svg>
            {error}
          </p>
        )}

        <button
          onClick={handleVerify}
          disabled={loading}
          className="w-full py-3 rounded-xl font-semibold text-sm mb-4 hover:opacity-90 transition-opacity disabled:opacity-60"
          style={{
            background: "linear-gradient(135deg, #F5B731, #d9a020)",
            color: "#1a1f3a",
          }}
        >
          {loading ? (
            <span className="flex items-center justify-center gap-2">
              <Spinner />
              Verifying...
            </span>
          ) : (
            "Verify Email"
          )}
        </button>

        <button
          onClick={() => void handleResend()}
          disabled={resending || resendSeconds > 0}
          className="text-xs text-muted-foreground hover:text-foreground transition-colors disabled:opacity-50"
        >
          {resending
            ? "Sending a new code..."
            : resendSeconds > 0
              ? `Resend available in ${resendSeconds}s`
              : "Didn't receive it? Resend code"}
        </button>
        <p className="text-[11px] text-muted-foreground mt-3">
          Code expires in 10 minutes
        </p>
      </div>
    </div>
  );
}
