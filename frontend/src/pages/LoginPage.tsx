import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, LockKeyhole, Mail } from "lucide-react";
import { Artwork } from "../components/auth/Artwork";
import { Brand, Spin } from "../components/ui/common";
import { Button } from "../components/ui/button";
import * as auth from "../services/firebase";

function GoogleIcon() {
  return (
    <svg viewBox="0 0 24 24" width="20" aria-hidden>
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.76h3.57c2.09-1.92 3.27-4.75 3.27-8.09Z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.76c-.99.66-2.25 1.05-3.71 1.05a6.61 6.61 0 0 1-6.2-4.56H2.12v2.84A11 11 0 0 0 12 23Z"
      />
      <path
        fill="#FBBC05"
        d="M5.8 14.07a6.6 6.6 0 0 1 0-4.14V7.09H2.12a11 11 0 0 0 0 9.82Z"
      />
      <path
        fill="#EA4335"
        d="M12 5.37c1.62 0 3.07.56 4.21 1.65l3.15-3.15A10.58 10.58 0 0 0 12 1a11 11 0 0 0-9.88 6.09L5.8 9.93A6.61 6.61 0 0 1 12 5.37Z"
      />
    </svg>
  );
}
const errors: Record<string, string> = {
  "auth/invalid-credential": "Check your email and password.",
  "auth/email-already-in-use":
    "This email already has an account. Try signing in.",
  "auth/weak-password":
    "Choose a stronger password with at least 6 characters.",
  "auth/popup-closed-by-user": "Google sign-in was cancelled.",
  "auth/too-many-requests": "Too many attempts. Please wait a few minutes.",
  "auth/network-request-failed": "Check your network and try again.",
};
export function LoginPage() {
  const loc = useLocation(),
    params = new URLSearchParams(loc.search),
    code = params.get("oobCode") || "";
  const reg = loc.pathname === "/register",
    forgot = loc.pathname === "/forgot",
    reset = params.get("mode") === "resetPassword",
    verify = params.get("mode") === "verifyEmail";
  const login = !reg && !forgot && !reset && !verify;
  const [show, setShow] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState("");
  const heading = reg
    ? "Create your account"
    : forgot
      ? "Forgot password?"
      : reset
        ? "Set a new password"
        : verify
          ? "Verify your email"
          : "Welcome back";
  const action = reg
    ? "Create account"
    : forgot
      ? "Send reset link"
      : reset
        ? "Update password"
        : verify
          ? "Verify email"
          : "Sign in";
  async function submit(e: FormEvent, google = false) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (google) await auth.google();
      else if (reg) await auth.register(email, password);
      else if (forgot) {
        await auth.forgot(email);
        setNotice("Check your email for a password reset link.");
      } else if (reset) {
        await auth.reset(code, password);
        setNotice("Password updated. You can now sign in.");
      } else if (verify) {
        await auth.verify(code);
        setNotice("Email verified. You can return to your meetings.");
      } else await auth.login(email, password);
    } catch (err) {
      setError(
        err && typeof err === "object" && "code" in err
          ? errors[String(err.code)] ||
              "Authentication failed. Check your details and try again."
          : (err as Error).message,
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth">
      <section className="illustration">
        <Brand />
        <div className="pitch">
          <Artwork />
          <h1>
            Meet smarter, <span>together.</span>
          </h1>
          <p>
            Video calls, team chat, and your AI assistant
            <br className="hidden xl:inline" /> in one place.
          </p>
        </div>
      </section>
      <section className="auth-right">
        <form className="auth-form" onSubmit={submit}>
          <h1>{heading}</h1>
          <p>
            {reg
              ? "Get started with HelloBuddy."
              : forgot
                ? "Enter your email to receive a reset link."
                : reset
                  ? "Choose a new password for your account."
                  : verify
                    ? "Confirm your address to finish signing up."
                    : "Sign in to your HelloBuddy account."}
          </p>
          {(reg || login) && (
            <>
              <Button
                variant="google"
                className="w-full"
                disabled={busy}
                type="button"
                onClick={(e) => submit(e, true)}
              >
                <GoogleIcon />
                Continue with Google
              </Button>
              <div className="divider">or continue with email</div>
            </>
          )}
          {!reset && !verify && (
            <label>
              Email address
              <div className="field">
                <Mail />
                <input
                  placeholder="you@example.com"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
            </label>
          )}
          {!forgot && !verify && (
            <div className="mt-5">
              <div className="row">
                <label htmlFor="password">
                  {reset ? "New password" : "Password"}
                </label>
                {login && <Link to="/forgot">Forgot password?</Link>}
              </div>
              <div className="field">
                <LockKeyhole />
                <input
                  id="password"
                  placeholder={
                    reg ? "At least 6 characters" : "Enter your password"
                  }
                  type={show ? "text" : "password"}
                  autoComplete={login ? "current-password" : "new-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={6}
                  required
                />
                <button
                  aria-label={show ? "Hide password" : "Show password"}
                  type="button"
                  onClick={() => setShow(!show)}
                >
                  {show ? <EyeOff /> : <Eye />}
                </button>
              </div>
            </div>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="mt-4">
              {notice}
            </p>
          )}
          <Button className="w-full mt-7" disabled={busy}>
            {busy ? (
              <Spin />
            ) : (
              <>
                {action}
                <ArrowRight />
              </>
            )}
          </Button>
          <div className="auth-foot">
            {login ? (
              <>
                Don’t have an account? <Link to="/register">Sign up</Link>
              </>
            ) : (
              <>
                {reg ? "Already have an account? " : ""}
                <Link to="/">{reg ? "Sign in" : "Back to sign in"}</Link>
              </>
            )}
          </div>
        </form>
      </section>
    </main>
  );
}
