"""Minimal MQTT 3.1.1 client over TLS, standard library only.

Just what the Bambu module needs: connect with user/password, subscribe, publish at QoS 0, receive
publishes, keep alive. Not a general MQTT client (no QoS 1/2, no retained handling, no wildcards logic).
"""
import select
import socket
import ssl
import struct
import threading
import time


def encode_length(n):
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def _str(s):
    b = s.encode()
    return struct.pack(">H", len(b)) + b


def packet(kind, flags, body):
    return bytes([(kind << 4) | flags]) + encode_length(len(body)) + body


def connect_packet(client_id, user, password, keepalive):
    body = _str("MQTT") + bytes([4, 0xC2]) + struct.pack(">H", keepalive) + _str(client_id) + _str(user) + _str(password)
    return packet(1, 0, body)


def subscribe_packet(topic, pid=1):
    return packet(8, 2, struct.pack(">H", pid) + _str(topic) + b"\x00")


def publish_packet(topic, payload):
    return packet(3, 0, _str(topic) + payload)


def parse_publish(flags, body):
    """Return (topic, payload) of a PUBLISH body. QoS 1/2 packets carry a packet id after the topic."""
    n = struct.unpack(">H", body[:2])[0]
    topic = body[2:2 + n].decode("utf-8", "replace")
    pos = 2 + n + (2 if (flags >> 1) & 3 else 0)
    return topic, body[pos:]


class Client:
    def __init__(self, host, port, client_id, user, password, keepalive=30, verify=False):
        self.host, self.port, self.client_id = host, port, client_id
        self.user, self.password, self.keepalive = user, password, keepalive
        self.verify = verify
        self.on_message = lambda topic, payload: None
        self.sock = None
        self.lock = threading.Lock()

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("closed")
            buf += chunk
        return buf

    def _read_packet(self):
        first = self._read(1)[0]
        mult, length = 1, 0
        while True:
            b = self._read(1)[0]
            length += (b & 127) * mult
            if not b & 128:
                break
            mult *= 128
        return first >> 4, first & 15, self._read(length) if length else b""

    def send(self, data):
        with self.lock:
            self.sock.sendall(data)

    def connect(self):
        ctx = ssl.create_default_context()
        if not self.verify:   # a printer on your LAN presents a self-signed certificate
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        raw = socket.create_connection((self.host, self.port), timeout=10)
        self.sock = ctx.wrap_socket(raw, server_hostname=self.host)
        self.send(connect_packet(self.client_id, self.user, self.password, self.keepalive))
        kind, _f, body = self._read_packet()
        if kind != 2 or len(body) < 2 or body[1] != 0:
            code = body[1] if len(body) > 1 else -1
            hint = {4: "bad user or password", 5: "not authorised, check the access code"}.get(code, "")
            raise ConnectionError(f"connection refused (code {code}{', ' + hint if hint else ''})")
        self.sock.settimeout(self.keepalive * 2)   # a stalled read mid-packet means a dead link

    def subscribe(self, topic):
        self.send(subscribe_packet(topic))

    def publish(self, topic, payload):
        self.send(publish_packet(topic, payload if isinstance(payload, bytes) else payload.encode()))

    def loop(self):
        """Blocks while connected; returns or raises when the link drops."""
        last_ping = time.time()
        while True:
            # wait for data without consuming any, so a ping never lands in the middle of a packet
            if not self.sock.pending() and not select.select([self.sock], [], [], self.keepalive / 2)[0]:
                self.send(b"\xc0\x00")   # PINGREQ
                last_ping = time.time()
                continue
            kind, flags, body = self._read_packet()
            if kind == 3:
                self.on_message(*parse_publish(flags, body))
            if time.time() - last_ping > self.keepalive / 2:
                self.send(b"\xc0\x00")
                last_ping = time.time()

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass
