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

export const join = (code, name, roll_no) =>
  call("/api/join", { method: "POST", body: { code: code.toUpperCase(), name, roll_no } });

export const adminLogin = (password) => call("/api/admin/login", { method: "POST", body: { password } });
export const createQuiz = (token, quiz) => call("/api/admin/quiz", { method: "POST", token, body: quiz });
export const listQuizzes = (token) => call("/api/admin/quizzes", { token });
export const createRoom = (token, quiz_id) => call("/api/admin/rooms", { method: "POST", token, body: { quiz_id } });
export const listRooms = (token) => call("/api/admin/rooms", { token });
