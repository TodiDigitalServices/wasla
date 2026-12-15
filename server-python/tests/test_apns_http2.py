"""A real HTTP/2 round trip against a local cleartext (h2c) server built with the h2 library."""

import asyncio
import json
import socket
import threading

import h2.config
import h2.connection
import h2.events
from helpers import ec_pem

from wasla import ApnsProvider


class H2Server:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        self.seen = []
        self.connections = 0
        self.stall = False  # True: accept requests but never answer
        self._stop = False
        threading.Thread(target=self._accept, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        h2conn = h2.connection.H2Connection(
            h2.config.H2Configuration(client_side=False, header_encoding="utf-8")
        )
        h2conn.initiate_connection()
        conn.sendall(h2conn.data_to_send())
        headers, bodies = {}, {}
        with conn:
            while True:
                try:
                    data = conn.recv(65535)
                except OSError:
                    return
                if not data:
                    return
                for event in h2conn.receive_data(data):
                    if isinstance(event, h2.events.RequestReceived):
                        headers[event.stream_id] = dict(event.headers)
                        bodies[event.stream_id] = b""
                    elif isinstance(event, h2.events.DataReceived):
                        bodies[event.stream_id] += event.data
                        h2conn.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                    elif isinstance(event, h2.events.StreamEnded):
                        self._respond(h2conn, event.stream_id, headers[event.stream_id], bodies[event.stream_id])
                conn.sendall(h2conn.data_to_send())

    def _respond(self, h2conn, stream_id, headers, body):
        path = headers[":path"]
        if self.stall:
            return
        self.seen.append({"path": path, "topic": headers.get("apns-topic"), "body": body.decode("utf-8")})
        if path.endswith("/dead"):
            payload = json.dumps({"reason": "Unregistered"}).encode()
            h2conn.send_headers(
                stream_id, [(":status", "410"), ("apns-id", "id-dead"), ("content-length", str(len(payload)))]
            )
            h2conn.send_data(stream_id, payload, end_stream=True)
        else:
            h2conn.send_headers(stream_id, [(":status", "200"), ("apns-id", "id-ok")], end_stream=True)

    def close(self):
        self._stop = True
        self.sock.close()


def test_real_http2_round_trip_through_one_reused_connection():
    server = H2Server()
    pem, _ = ec_pem()
    apns = ApnsProvider(
        pem,
        "ABC123DEFG",
        "TEAM123456",
        "com.todi.demo",
        hosts={"production": server.url, "sandbox": server.url},
    )

    async def run():
        warm = await apns.send({"provider": "apns", "token": "warm"}, {"title": "مرحبا"})
        ok, dead = await asyncio.gather(
            apns.send({"provider": "apns", "token": "live"}, {"title": "Hi"}),
            apns.send({"provider": "apns", "token": "dead", "env": "sandbox"}, {"title": "Hi"}),
        )
        await apns.close()
        return warm, ok, dead

    try:
        warm, ok, dead = asyncio.run(run())
    finally:
        server.close()

    assert warm.ok is True
    assert ok.ok is True
    assert ok.id == "id-ok"
    assert dead.ok is False
    assert dead.id == "id-dead"
    assert dead.error == "Unregistered"
    assert dead.invalid_token is True
    assert len(server.seen) == 3
    assert server.seen[0]["topic"] == "com.todi.demo"
    assert json.loads(server.seen[0]["body"])["aps"]["alert"] == {"title": "مرحبا"}
    assert server.connections == 1, "one HTTP/2 connection is reused for every request"


def test_a_stalled_connection_times_out_then_a_new_one_is_opened():
    server = H2Server()
    server.stall = True
    pem, _ = ec_pem()
    apns = ApnsProvider(
        pem,
        "ABC123DEFG",
        "TEAM123456",
        "com.todi.demo",
        hosts={"production": server.url, "sandbox": server.url},
        timeout=0.2,
    )

    async def run():
        first = await apns.send({"provider": "apns", "token": "t"}, {"title": "Hi"})
        server.stall = False
        second = await apns.send({"provider": "apns", "token": "t"}, {"title": "Hi"})
        await apns.close()
        return first, second

    try:
        first, second = asyncio.run(run())
    finally:
        server.close()

    assert first.error == "TIMEOUT"
    assert first.retryable is True
    assert second.ok is True
    assert server.connections == 2, "the stalled connection was dropped"
