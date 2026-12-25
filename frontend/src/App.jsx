import { useState } from "react";
import Join from "./pages/Join";
import Quiz from "./pages/Quiz";
import Admin from "./pages/Admin";

const KEY = "quiz-session";

function loadSession() {
  try {
    return JSON.parse(localStorage.getItem(KEY));
  } catch {
    return null;
  }
}

export default function App() {
  const [session, setSession] = useState(loadSession);

  if (location.pathname.startsWith("/admin")) return <Admin />;

  if (!session) {
    return (
      <Join
        onJoined={(s) => {
          localStorage.setItem(KEY, JSON.stringify(s));
          setSession(s);
        }}
      />
    );
  }
  return (
    <Quiz
      session={session}
      onLeave={() => {
        localStorage.removeItem(KEY);
        setSession(null);
      }}
    />
  );
}
