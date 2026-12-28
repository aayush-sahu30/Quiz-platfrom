import { useState } from "react";
import { join } from "../lib/api";

const field =
  "w-full rounded-lg border border-line bg-white px-4 py-3 text-lg placeholder:text-muted/70";

// A rejoin secret is tied to one (room code, roll number) and stored separately from the
// main session (see App.jsx), so it survives "Leave quiz" and token expiry. It lets THIS
// device silently prove "I'm the same student" on a later join, without which a classmate
// who merely knows the roll number could otherwise claim the session instead (see
// api/join.py). It is not sensitive like a password — it only ever matters for this one
// room — so plain localStorage is an appropriate, simple place for it.
function secretKey(code, roll) {
  return `quiz-rejoin:${code.trim().toUpperCase()}:${roll.trim().toUpperCase()}`;
}

export default function Join({ onJoined }) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [roll, setRoll] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const key = secretKey(code, roll);
      const stored = localStorage.getItem(key) || undefined;
      const res = await join(code.trim(), name.trim(), roll.trim(), stored);
      if (res.rejoin_secret) localStorage.setItem(key, res.rejoin_secret);
      onJoined({ token: res.token, name: res.name, code: res.code });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-10">
      <h1 className="text-3xl font-bold">Join the quiz</h1>
      <p className="mt-2 text-muted">Enter the room code shown on the screen.</p>

      <form onSubmit={submit} className="mt-8 space-y-4">
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Room code</span>
          <input
            className={`${field} text-center font-mono text-2xl tracking-[0.4em] uppercase`}
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase().slice(0, 6))}
            placeholder="ABC234"
            autoCapitalize="characters"
            autoComplete="off"
            required
            minLength={6}
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Your name</span>
          <input className={field} value={name} onChange={(e) => setName(e.target.value)} maxLength={40} required />
        </label>
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Roll number</span>
          <input className={field} value={roll} onChange={(e) => setRoll(e.target.value)} maxLength={30} required />
        </label>

        {error && (
          <p role="alert" className="rounded-lg bg-bad/10 px-4 py-3 text-bad">
            {error}
          </p>
        )}

        <button
          disabled={busy || code.length !== 6}
          className="w-full rounded-lg bg-accent px-4 py-3 text-lg font-semibold text-white disabled:opacity-50"
        >
          {busy ? "Joining…" : "Join quiz"}
        </button>
      </form>
    </main>
  );
}
