// Same message types as backend/app/ws/messages.py. Change both together.
export const M = {
  WELCOME: "hi",
  QUESTION: "q",
  ACK: "ack",
  CLOSED: "cl",
  LEADERBOARD: "lb",
  END: "end",
  PONG: "pong",
  ADMIN_STATE: "adm_state",
  ANSWER: "ans",
  PING: "ping",
  ADMIN: "adm",
};

// crypto.randomUUID() only exists on https/localhost, so keep a fallback for LAN testing over http.
export function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
