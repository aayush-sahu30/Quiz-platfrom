import { useEffect, useState } from "react";
import useSocket from "../hooks/useSocket";
import {
  adminLogin, createQuiz, createRoom, downloadCsv, listParticipants,
  listQuizzes, listRooms, resetParticipantSecret,
} from "../lib/api";
import { M } from "../lib/messages";
import { Standings } from "./Result";

const SAMPLE = JSON.stringify(
  [
    { body: "Which protocol keeps one open connection for real-time messages?", options: ["HTTP/1.0", "WebSocket", "FTP", "SMTP"], correct_option: 1, points: 10, time_limit_sec: 20 },
    { body: "What does a Docker image contain?", options: ["Only source code", "A running VM", "App code plus its dependencies", "A database"], correct_option: 2, points: 10, time_limit_sec: 20 },
  ],
  null,
  2
);

const box = "rounded-xl border border-line bg-white p-5";
const input = "w-full rounded-lg border border-line bg-white px-3 py-2";
const primary = "rounded-lg bg-accent px-4 py-2.5 font-semibold text-white disabled:opacity-50";
const secondary = "rounded-lg border border-line bg-white px-4 py-2.5 font-semibold disabled:opacity-50";

export default function Admin() {
  const [token, setToken] = useState(() => sessionStorage.getItem("admin-token") || "");
  const [code, setCode] = useState(() => sessionStorage.getItem("admin-room") || "");

  const logout = () => {
    sessionStorage.clear();
    setToken("");
    setCode("");
  };
  const chooseRoom = (c) => {
    if (c) sessionStorage.setItem("admin-room", c);
    else sessionStorage.removeItem("admin-room");
    setCode(c);
  };

  if (!token) {
    return (
      <Login
        onToken={(t) => {
          sessionStorage.setItem("admin-token", t);
          setToken(t);
        }}
      />
    );
  }
  if (!code) return <Setup token={token} onRoom={chooseRoom} onLogout={logout} />;
  return <Control token={token} code={code} onBack={() => chooseRoom("")} onLogout={logout} />;
}

function Login({ onToken }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onToken((await adminLogin(password)).token);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-5">
      <h1 className="text-2xl font-bold">Admin login</h1>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <input type="password" className={input} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" required />
        {error && <p role="alert" className="text-bad">{error}</p>}
        <button className={`${primary} w-full`} disabled={busy}>
          {busy ? "Checking…" : "Log in"}
        </button>
      </form>
    </main>
  );
}

function Setup({ token, onRoom, onLogout }) {
  const [quizzes, setQuizzes] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [title, setTitle] = useState("");
  const [json, setJson] = useState(SAMPLE);
  const [msg, setMsg] = useState("");

  const refresh = () => {
    listQuizzes(token).then(setQuizzes).catch((e) => setMsg(e.message));
    listRooms(token).then(setRooms).catch(() => {});
  };
  useEffect(refresh, []);

  async function saveQuiz() {
    setMsg("");
    try {
      await createQuiz(token, { title, questions: JSON.parse(json) });
      setTitle("");
      refresh();
      setMsg("Quiz saved.");
    } catch (e) {
      setMsg(e.message);
    }
  }
  async function openRoom(quizId) {
    try {
      onRoom((await createRoom(token, quizId)).code);
    } catch (e) {
      setMsg(e.message);
    }
  }

  return (
    <main className="mx-auto max-w-3xl space-y-6 px-5 py-8">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Quiz setup</h1>
        <button className={secondary} onClick={onLogout}>Log out</button>
      </header>
      {msg && <p role="status" className={`${box} text-sm`}>{msg}</p>}

      <section className={`${box} space-y-3`}>
        <h2 className="font-semibold">New quiz</h2>
        <input className={input} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Quiz title" />
        <textarea className={`${input} h-56 font-mono text-sm`} value={json} onChange={(e) => setJson(e.target.value)} spellCheck={false} aria-label="Questions as JSON" />
        <p className="text-sm text-muted">Each question: body, options, correct_option (0 = first option), points, time_limit_sec (5 to 300).</p>
        <button className={primary} onClick={saveQuiz} disabled={!title.trim()}>Save quiz</button>
      </section>

      <section className={`${box} space-y-3`}>
        <h2 className="font-semibold">Start a room from a quiz</h2>
        {quizzes.length === 0 && <p className="text-muted">No quizzes yet. Save one above.</p>}
        {quizzes.map((q) => (
          <div key={q.id} className="flex items-center justify-between gap-3">
            <span>{q.title} <span className="text-muted">({q.questions} questions)</span></span>
            <button className={primary} onClick={() => openRoom(q.id)}>Create room</button>
          </div>
        ))}
      </section>

      {rooms.length > 0 && (
        <section className={`${box} space-y-3`}>
          <h2 className="font-semibold">Existing rooms</h2>
          {rooms.map((r) => (
            <div key={r.code} className="flex items-center justify-between gap-3">
              <span><span className="font-mono">{r.code}</span> <span className="text-muted">{r.status}, {r.players} players</span></span>
              <button className={secondary} onClick={() => onRoom(r.code)}>Open</button>
            </div>
          ))}
        </section>
      )}
    </main>
  );
}

function Control({ token, code, onBack, onLogout }) {
  const [state, setState] = useState(null);
  const [top, setTop] = useState([]);
  const [csvBusy, setCsvBusy] = useState(false);
  const [csvError, setCsvError] = useState("");
  const [showParticipants, setShowParticipants] = useState(false);

  const { status, send } = useSocket({
    token,
    room: code,
    onMessage: (msg) => {
      if (msg.t === M.ADMIN_STATE) {
        setState(msg);
        setTop(msg.top || []);
      } else if (msg.t === M.LEADERBOARD || msg.t === M.END) {
        setTop(msg.top);
      }
    },
  });

  // Ask for fresh counts every 5 seconds (also keeps the connection alive).
  useEffect(() => {
    const id = setInterval(() => send({ t: M.ADMIN, a: "state" }), 5000);
    return () => clearInterval(id);
  }, [send]);

  const act = (a) => send({ t: M.ADMIN, a });
  const st = state?.st;
  const last = state && state.pos >= state.n;

  async function handleDownload() {
    setCsvError("");
    setCsvBusy(true);
    try {
      await downloadCsv(token, code);
    } catch (e) {
      setCsvError(e.message);
    } finally {
      setCsvBusy(false);
    }
  }

  if (status === "rejected") {
    return (
      <main className="mx-auto max-w-md space-y-4 px-5 py-10">
        <p role="alert" className={box}>Session expired or room not found.</p>
        <button className={primary} onClick={onLogout}>Log in again</button>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-5 py-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-muted">Room code</p>
          <p className="font-mono text-6xl font-bold tracking-[0.3em]">{code}</p>
        </div>
        <div className="flex gap-2">
          <button className={secondary} onClick={handleDownload} disabled={csvBusy}>
            {csvBusy ? "Downloading…" : "Download CSV"}
          </button>
          <button className={secondary} onClick={() => setShowParticipants((v) => !v)}>Participants</button>
          <button className={secondary} onClick={onBack}>Rooms</button>
        </div>
      </header>
      {csvError && <p role="alert" className="rounded-lg bg-bad/10 px-4 py-2 text-bad">{csvError}</p>}

      {status !== "open" && <p role="status" className="rounded-lg bg-bad/10 px-4 py-2 text-bad">Connecting to the server…</p>}
      {state?.err === "save_failed" && (
        <p role="alert" className="rounded-lg bg-bad/10 px-4 py-2 text-bad">
          That action could not be saved (a database problem). Nothing changed — press the
          button again once it's working.
        </p>
      )}

      <section className={`${box} flex flex-wrap items-center gap-6`}>
        <Stat label="Status" value={st || "…"} />
        <Stat label="Question" value={state ? `${state.pos} / ${state.n}` : "…"} />
        <Stat label="Joined" value={state?.players ?? "…"} />
        <Stat label="Online now" value={state?.online ?? "…"} />
        <div className="ml-auto flex flex-wrap gap-2">
          <button className={primary} disabled={st !== "lobby"} onClick={() => act("start")}>Start quiz</button>
          <button className={primary} disabled={st !== "closed"} onClick={() => act("next")}>{last ? "Show final results" : "Next question"}</button>
          <button className={secondary} disabled={st !== "open"} onClick={() => act("close")}>Close question now</button>
          <button className={secondary} disabled={!st || st === "finished"} onClick={() => window.confirm("End the quiz for everyone?") && act("end")}>End quiz</button>
        </div>
      </section>

      {showParticipants && <Participants token={token} code={code} />}

      <section>
        <h2 className="mb-2 text-xl font-semibold">Top 20 {st === "open" && <span className="text-base font-normal text-muted">(updates when the question closes)</span>}</h2>
        {top.length ? <Standings top={top} /> : <p className={`${box} text-muted`}>The leaderboard appears after the first question closes.</p>}
      </section>
    </main>
  );
}

function Participants({ token, code }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  const refresh = () => {
    setError("");
    listParticipants(token, code).then(setRows).catch((e) => setError(e.message));
  };
  useEffect(refresh, [code]);

  async function reset(id) {
    setBusyId(id);
    try {
      await resetParticipantSecret(token, id);
      refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className={`${box} space-y-3`}>
      <h2 className="font-semibold">Participants</h2>
      <p className="text-sm text-muted">
        "Protected" means that roll number can only rejoin from the device it first joined
        from. If a student loses their phone or clears their browser, use{" "}
        <span className="font-semibold">Reset session</span> so they can rejoin fresh.
      </p>
      {error && <p role="alert" className="text-bad">{error}</p>}
      {!rows && !error && <p className="text-muted">Loading…</p>}
      {rows && rows.length === 0 && <p className="text-muted">Nobody has joined yet.</p>}
      {rows && rows.length > 0 && (
        <div className="divide-y divide-line">
          {rows.map((p) => (
            <div key={p.id} className="flex items-center justify-between gap-3 py-2">
              <span>
                {p.name} <span className="text-muted font-mono">{p.roll_no}</span>{" "}
                {p.protected ? (
                  <span className="text-xs text-good">Protected</span>
                ) : (
                  <span className="text-xs text-muted">Not protected yet</span>
                )}
              </span>
              <button className={secondary} disabled={busyId === p.id} onClick={() => reset(p.id)}>
                {busyId === p.id ? "Resetting…" : "Reset session"}
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function Stat({ label, value }) {
  return (
    <div>
      <p className="text-sm text-muted">{label}</p>
      <p className="text-2xl font-bold capitalize tabular-nums">{value}</p>
    </div>
  );
}
