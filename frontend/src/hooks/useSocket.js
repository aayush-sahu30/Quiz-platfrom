import { useCallback, useEffect, useRef, useState } from "react";

// One WebSocket per page. Handles heartbeat, reconnect with exponential backoff + jitter.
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
    let retryTimer;

    const connect = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      const params = new URLSearchParams({ token });
      if (room) params.set("room", room);
      const ws = new WebSocket(`${scheme}://${location.host}/ws?${params}`);
      wsRef.current = ws;

      ws.onopen = () => {
        tries = 0;
        setStatus("open");
        openRef.current?.();
        heartbeat = setInterval(() => {
          if (ws.readyState === 1) ws.send('{"t":"ping"}');
        }, 25000);
      };
      ws.onmessage = (event) => messageRef.current?.(JSON.parse(event.data));
      ws.onclose = (event) => {
        clearInterval(heartbeat);
        if (stopped) return;
        if (event.code === 4409) return setStatus("replaced");
        if (event.code >= 4400 && event.code < 4500) return setStatus("rejected");
        setStatus("reconnecting");
        const base = Math.min(15000, 500 * 2 ** tries++);
        retryTimer = setTimeout(connect, base * (0.5 + Math.random() * 0.5)); // jitter spreads 700 reconnects
      };
    };

    connect();
    return () => {
      stopped = true;
      clearInterval(heartbeat);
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
