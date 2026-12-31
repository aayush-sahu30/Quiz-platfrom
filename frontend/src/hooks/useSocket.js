import { useCallback, useEffect, useRef, useState } from "react";

const PING_INTERVAL_MS = 25000;
// A real server reply (to our ping, or anything else it sends) proves the connection is
// genuinely alive. If NOTHING arrives for this long, we stop trusting the browser's own
// "the socket is still open" state and force a reconnect ourselves. This matters because a
// phone's Wi-Fi can go silent without the OS or browser ever firing a close event — the
// JavaScript WebSocket object can sit there reporting readyState === OPEN for a long time
// with no data actually flowing, so a dropped answer would otherwise not be resent until
// something else (a user action, the OS eventually timing out the TCP connection) happened
// to notice. 35s gives one ping (25s) plus a generous 10s grace for a reply to come back.
const LIVENESS_TIMEOUT_MS = 35000;

// One WebSocket per page. Handles heartbeat, reconnect with exponential backoff + jitter, and
// detects a connection that LOOKS open but has actually gone silent (see LIVENESS_TIMEOUT_MS).
// Close codes 44xx from the server mean "do not retry" (bad token, room gone, replaced by a newer tab).
export default function useSocket({ token, room, enabled = true, onMessage, onOpen }) {
  const [status, setStatus] = useState("connecting"); // connecting | open | reconnecting | replaced | rejected
  const wsRef = useRef(null);
  const messageRef = useRef(onMessage);
  const openRef = useRef(onOpen);
  messageRef.current = onMessage;
  openRef.current = onOpen;

  useEffect(() => {
    if (!token || !enabled) return undefined;
    let stopped = false;
    let tries = 0;
    let heartbeat;
    let livenessCheck;
    let retryTimer;
    let lastActivity = 0;

    const connect = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      const params = new URLSearchParams({ token });
      if (room) params.set("room", room);
      const ws = new WebSocket(`${scheme}://${location.host}/ws?${params}`);
      wsRef.current = ws;

      ws.onopen = () => {
        tries = 0;
        lastActivity = Date.now();
        setStatus("open");
        openRef.current?.();
        heartbeat = setInterval(() => {
          if (ws.readyState === 1) ws.send('{"t":"ping"}');
        }, PING_INTERVAL_MS);
        livenessCheck = setInterval(() => {
          if (Date.now() - lastActivity > LIVENESS_TIMEOUT_MS) {
            ws.close(4000, "no reply within the liveness timeout");   // triggers onclose below, which reconnects
          }
        }, 5000);
      };
      ws.onmessage = (event) => {
        lastActivity = Date.now();
        messageRef.current?.(JSON.parse(event.data));
      };
      ws.onclose = (event) => {
        clearInterval(heartbeat);
        clearInterval(livenessCheck);
        if (stopped) return;
        if (event.code === 4409) return setStatus("replaced");
        if (event.code >= 4400 && event.code < 4500 && event.code !== 4000) return setStatus("rejected");
        setStatus("reconnecting");
        const base = Math.min(15000, 500 * 2 ** tries++);
        retryTimer = setTimeout(connect, base * (0.5 + Math.random() * 0.5)); // jitter spreads 700 reconnects
      };
    };

    connect();
    return () => {
      stopped = true;
      clearInterval(heartbeat);
      clearInterval(livenessCheck);
      clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, [token, room, enabled]);

  const send = useCallback((obj) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === 1) {
      ws.send(JSON.stringify(obj));
      return true;
    }
    return false;
  }, []);

  return { status, send };
}
