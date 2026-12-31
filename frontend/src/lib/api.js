async function call(path, { method = "GET", body, token } = {}) {
  const res = await fetch(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail || detail;
    } catch {
      /* keep statusText */
    }
    throw new Error(detail);
  }
  return res.json();
}

// rejoin_secret: pass back the value /api/join returned the first time this student joined
// this room (see App.jsx), so a routine re-join on the SAME device (for example after the
// 12-hour login expires) succeeds silently. Without it, the server can't tell "the real
// student is back" from "a classmate who merely knows the roll number" apart, and refuses.
export const join = (code, name, roll_no, rejoin_secret) =>
  call("/api/join", { method: "POST", body: { code: code.toUpperCase(), name, roll_no, rejoin_secret } });

export const adminLogin = (password) => call("/api/admin/login", { method: "POST", body: { password } });
export const createQuiz = (token, quiz) => call("/api/admin/quiz", { method: "POST", token, body: quiz });
export const listQuizzes = (token) => call("/api/admin/quizzes", { token });
export const createRoom = (token, quiz_id) => call("/api/admin/rooms", { method: "POST", token, body: { quiz_id } });
export const listRooms = (token) => call("/api/admin/rooms", { token });
export const listParticipants = (token, code) => call(`/api/admin/rooms/${code}/participants`, { token });
export const resetParticipantSecret = (token, id) =>
  call(`/api/admin/participants/${id}/reset-secret`, { method: "POST", token });

// The CSV download now goes through fetch with the Authorization header, not a plain link
// with the token in the URL (a URL like that can sit in browser history or a shared
// computer's autocomplete long after the admin logs out).
export async function downloadCsv(token, code) {
  const res = await fetch(`/api/admin/export/${code}.csv`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error("Could not download the CSV. Try again, or check the room code.");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `results-${code}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
