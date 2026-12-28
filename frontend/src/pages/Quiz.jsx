import { useEffect, useRef, useState } from "react";
import useSocket from "../hooks/useSocket";
import { createClock } from "../lib/clock";
import { M, uuid } from "../lib/messages";
import Result from "./Result";

const letter = (i) => String.fromCharCode(65 + i);

const ACK_TEXT = {
  sending: "Sending your answer…",
  retry: "Connection problem, retrying…",
  ok: "Answer received. It is final.",
  dup: "Answer received. It is final.",
  already: "You already answered this question. Your first answer counts.",
  late: "Too late. This answer was not counted.",
  bad: "That option does not exist.",
};

export default function Quiz({ session, onLeave }) {
  const clock = useRef(createClock()).current;
  const pending = useRef(null);       // answer sent but not yet acknowledged (resent after reconnect)
  const sendRef = useRef(null);
  const questionRef = useRef(null);
  const autoSubmitRef = useRef(null);

  const [phase, setPhase] = useState("lobby"); // lobby | open | closed | finished
  const [question, setQuestion] = useState(null);
  const [selected, setSelected] = useState(null);
  const [locked, setLocked] = useState(null);
  const [ack, setAck] = useState(null);
  const [result, setResult] = useState(null);
  const [top, setTop] = useState([]);
  const [own, setOwn] = useState({ sc: 0, rk: null });
  const [remain, setRemain] = useState(0);
  questionRef.current = question;

  function resetAnswerState() {
    setSelected(null);
    setLocked(null);
    setAck(null);
    setResult(null);
    pending.current = null;
  }

  function onMessage(msg) {
    switch (msg.t) {
      case M.WELCOME: {
        // Sent on every (re)connect: carries everything needed to continue where we left off.
        clock.update(msg.now);
        setOwn({ sc: msg.sc ?? 0, rk: msg.rk ?? null });
        setPhase(msg.st);
        if (msg.st === "open") {
          const sameQuestion = questionRef.current?.q === msg.q;
          setQuestion({ q: msg.q, n: msg.n, b: msg.b, o: msg.o, dl: msg.dl, tl: msg.tl });
          if (!sameQuestion) resetAnswerState();
          if (msg.ans !== null && msg.ans !== undefined) {
            setSelected(msg.ans);
            setLocked(msg.ans);
            setAck("ok");
            pending.current = null;
          }
        } else if (msg.st === "closed" || msg.st === "finished") {
          // The server always includes this question's own text (msg.b/msg.o) here, and we
          // always use it rather than whatever "question" we had cached locally. A student
          // who was disconnected for an ENTIRE question has no local copy of it at all (or,
          // worse, still has the PREVIOUS question on screen) — without this, the result
          // screen could show the right answer letter next to the wrong question's text.
          setQuestion({ q: msg.q, n: msg.n, b: msg.b, o: msg.o, dl: 0, tl: 0 });
          setResult({ ok: msg.ok, pts: msg.pts, co: msg.co, ans: msg.ans });
          setTop(msg.top || []);
        }
        break;
      }
      case M.QUESTION:
        clock.update(msg.now);
        resetAnswerState();
        setQuestion({ q: msg.q, n: msg.n, b: msg.b, o: msg.o, dl: msg.dl, tl: msg.tl });
        setPhase("open");
        break;
      case M.ACK: {
        const p = pending.current;
        if (!p || p.sid !== msg.sid) break;
        if (msg.r === "err") {
          setAck("retry");
          setTimeout(() => sendRef.current?.(p), 1500); // same submission id, so a retry never double-scores
          break;
        }
        pending.current = null;
        setAck(msg.r);
        break;
      }
      case M.CLOSED:
        setOwn({ sc: msg.sc, rk: msg.rk });
        // Same reasoning as the welcome handler above: trust the server's own question text
        // for this result, in case this student's local "question" is for a different one
        // (for example a reconnect raced with this exact message — belt and braces).
        if (msg.b && msg.o) setQuestion((q) => ({ ...(q || {}), q: msg.q, n: msg.n, b: msg.b, o: msg.o }));
        setResult({ ok: msg.ok, pts: msg.pts, co: msg.co, ans: msg.ans });
        pending.current = null;
        setPhase("closed");
        break;
      case M.LEADERBOARD:
        setTop(msg.top);
        break;
      case M.END:
        setTop(msg.top);
        setPhase("finished");
        break;
      default:
    }
  }

  const { status, send } = useSocket({
    token: session.token,
    onMessage,
    onOpen: () => {
      // No clock.reset() here on purpose (see lib/clock.js): the welcome message that follows
      // will correct the offset if needed, but the OLD correction stays in effect in the
      // meantime, instead of a short window with no correction at all.
      if (pending.current) sendRef.current?.(pending.current); // resend an unacknowledged answer
    },
  });
  sendRef.current = send;

  function submit() {
    if (!question || selected === null || locked !== null || pending.current) return;
    const msg = { t: M.ANSWER, sid: uuid(), q: question.q, o: selected };
    pending.current = msg;
    setLocked(selected);
    setAck("sending");
    send(msg); // if offline, onOpen resends it after reconnect
  }
  autoSubmitRef.current = () => {
    if (selected !== null && locked === null) submit(); // time ran out with a choice selected
  };

  // The countdown runs here in the browser. No requests are made for it.
  useEffect(() => {
    if (phase !== "open" || !question) return undefined;
    const tick = () => {
      const r = clock.remaining(question.dl);
      setRemain(r);
      if (r <= 0) autoSubmitRef.current?.();
    };
    tick();
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  }, [phase, question]);

  if (status === "replaced" || status === "rejected") {
    return (
      <Shell session={session}>
        <p role="alert" className="rounded-xl border border-line bg-white p-5">
          {status === "replaced"
            ? "This quiz was opened in another tab or device, so this one was disconnected."
            : "Your session is no longer valid. Join the room again."}
        </p>
        <button onClick={onLeave} className="mt-4 w-full rounded-lg bg-accent px-4 py-3 font-semibold text-white">
          Join again
        </button>
      </Shell>
    );
  }

  const seconds = Math.ceil(remain / 1000);
  const pct = question?.tl ? Math.min(100, (remain / question.tl) * 100) : 0;
  const timeUp = remain <= 0;

  return (
    <Shell session={session} status={status} own={phase === "lobby" ? null : own}>
      {phase === "lobby" && (
        <p className="rounded-xl border border-line bg-white p-6 text-center text-lg">
          You are in. Waiting for the host to start…
        </p>
      )}

      {phase === "open" && question && (
        <section className="space-y-5">
          <div>
            <div className="mb-2 flex items-baseline justify-between">
              <span className="text-muted">
                Question {question.q} of {question.n}
              </span>
              <span className={`text-2xl font-bold tabular-nums ${seconds <= 5 ? "text-bad" : ""}`}>{seconds}s</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-line">
              <div className={`h-full ${seconds <= 5 ? "bg-bad" : "bg-accent"}`} style={{ width: `${pct}%` }} />
            </div>
          </div>

          <h2 className="text-xl font-semibold leading-snug">{question.b}</h2>

          <div className="space-y-3" role="radiogroup" aria-label="Answer options">
            {question.o.map((text, i) => {
              const chosen = selected === i;
              const disabled = locked !== null || timeUp;
              return (
                <button
                  key={i}
                  role="radio"
                  aria-checked={chosen}
                  disabled={disabled}
                  onClick={() => setSelected(i)}
                  className={`flex w-full items-center gap-4 rounded-xl border-2 px-4 py-4 text-left text-lg transition-colors ${
                    chosen ? "border-accent bg-accent/10" : "border-line bg-white"
                  } ${disabled && !chosen ? "opacity-60" : ""}`}
                >
                  <span
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg font-bold ${
                      chosen ? "bg-accent text-white" : "bg-mist"
                    }`}
                  >
                    {letter(i)}
                  </span>
                  <span>{text}</span>
                </button>
              );
            })}
          </div>

          {locked === null ? (
            <button
              onClick={submit}
              disabled={selected === null || timeUp}
              className="w-full rounded-lg bg-accent px-4 py-3 text-lg font-semibold text-white disabled:opacity-50"
            >
              {timeUp ? "Time is up" : "Submit answer"}
            </button>
          ) : (
            <p role="status" className="rounded-lg bg-white px-4 py-3 text-center">
              {ACK_TEXT[ack] || ACK_TEXT.sending}
            </p>
          )}
          {locked === null && selected !== null && !timeUp && (
            <p className="text-center text-sm text-muted">Submitting is final. If time runs out, your selection is sent.</p>
          )}
        </section>
      )}

      {(phase === "closed" || phase === "finished") && (
        <Result
          result={result}
          own={own}
          top={top}
          me={session.name}
          question={question}
          final={phase === "finished"}
          onLeave={onLeave}
        />
      )}
    </Shell>
  );
}

function Shell({ session, status, own, children }) {
  return (
    <main className="mx-auto min-h-screen max-w-xl px-5 py-6">
      <header className="mb-6 flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-semibold">{session.name}</p>
          <p className="text-sm text-muted">
            Room <span className="font-mono">{session.code}</span>
          </p>
        </div>
        {own && <p className="shrink-0 text-right text-sm text-muted">Score {own.sc}</p>}
      </header>
      {status && status !== "open" && (
        <p role="status" className="mb-4 rounded-lg bg-bad/10 px-4 py-2 text-bad">
          {status === "connecting" ? "Connecting…" : "Connection lost. Reconnecting…"}
        </p>
      )}
      {children}
    </main>
  );
}
