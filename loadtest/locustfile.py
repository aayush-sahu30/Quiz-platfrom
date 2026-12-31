"""Load test: fake students join a room and answer every question over a real WebSocket.

Setup:   pip install locust websocket-client
Run:     ROOM_CODE=ABC234 locust -f loadtest/locustfile.py --host http://localhost:8000
         (open http://localhost:8089, start with 100 users, then 300, 500, 700, 1000)
Before each run: create a fresh room in /admin, then press "Start quiz" once the users are connected.
Reports: join time, websocket connect time, and answer->ack latency (the "answer_ack" row).

IMPORTANT: this uses ws.settimeout() so recv() returns periodically even with no incoming
message, letting us send a heartbeat ping while just sitting idle (e.g. waiting for the admin
to press Start). An earlier version called a plain, un-timed-out recv() and only checked
whether 25 seconds had passed AFTER a message arrived — so a "student" waiting with nothing
coming in never got a chance to ping, and the real server's own 75-second idle timeout would
close the connection first. That produced a wave of fake ws_session failures that had nothing
to do with the server's actual capacity, making the load test results untrustworthy.
"""
import json
import os
import random
import time
import uuid

import websocket  # websocket-client
from locust import HttpUser, between, task
from locust.exception import StopUser

ROOM_CODE = os.environ.get("ROOM_CODE", "")


class Student(HttpUser):
    # HttpUser (not plain User) is what actually provides self.client — a bare User has no
    # such attribute at all, so every earlier run of this file crashed on its very first
    # request (`'Student' object has no attribute 'client'`), before a single real answer or
    # WebSocket connection was ever tested. Confirmed by reproducing the exact error locally.
    wait_time = between(0, 0)

    def report(self, name, ms, length=0, error=None):
        self.environment.events.request.fire(
            request_type="WS", name=name, response_time=ms, response_length=length,
            exception=error, context={},
        )

    @task
    def play(self):
        # 1) join over HTTP
        start = time.time()
        uid = uuid.uuid4().hex[:8]
        res = self.client.post("/api/join", json={"code": ROOM_CODE, "name": f"Load {uid}", "roll_no": f"LT-{uid}"})
        if res.status_code != 200:
            raise StopUser()
        token = res.json()["token"]

        # 2) open the single WebSocket
        ws_url = self.host.replace("http", "ws", 1) + f"/ws?token={token}"
        start = time.time()
        try:
            ws = websocket.create_connection(ws_url, timeout=300)
        except Exception as e:
            self.report("ws_connect", (time.time() - start) * 1000, error=e)
            raise StopUser()
        self.report("ws_connect", (time.time() - start) * 1000)
        ws.settimeout(10)   # recv() now returns (via an exception) at least every 10s

        last_ping = time.time()
        try:
            while True:
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    if time.time() - last_ping > 25:   # keep pinging even if nothing has arrived
                        ws.send('{"t":"ping"}')
                        last_ping = time.time()
                    continue
                msg = json.loads(raw)
                if msg["t"] == "q":
                    time.sleep(random.uniform(0.5, 4))          # "thinking time"
                    sid = str(uuid.uuid4())
                    sent = time.time()
                    ws.send(json.dumps({"t": "ans", "sid": sid, "q": msg["q"], "o": random.randrange(len(msg["o"]))}))
                    while True:                                   # wait for the ack of this answer
                        reply = json.loads(ws.recv())
                        if reply["t"] == "ack" and reply["sid"] == sid:
                            err = None if reply["r"] == "ok" else Exception(f"ack {reply['r']}")
                            self.report("answer_ack", (time.time() - sent) * 1000, error=err)
                            break
                elif msg["t"] == "end":
                    break
                if time.time() - last_ping > 25:
                    ws.send('{"t":"ping"}')
                    last_ping = time.time()
        except Exception as e:
            self.report("ws_session", 0, error=e)
        finally:
            ws.close()
        raise StopUser()
