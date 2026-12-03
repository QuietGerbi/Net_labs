import socket
import struct
import threading
import time

from dns_message import encode_name
from proxy import Proxy


def make_response(qname, answers, rcode=0, qid=7):
    body = encode_name(qname) + struct.pack("!HH", 1, 1)
    for owner, rtype, ttl, rdata in answers:
        body += encode_name(owner) + struct.pack("!HHIH", rtype, 1, ttl, len(rdata)) + rdata
    return struct.pack("!HHHHHH", qid, 0x8180 | rcode, 1, len(answers), 0, 0) + body


def a(owner, ip, ttl):
    return owner, 1, ttl, socket.inet_aton(ip)


def cname(owner, target, ttl):
    return owner, 5, ttl, encode_name(target)


def wait_until(pred, timeout=3.0, step=0.01):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(step)
    return pred()


def recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            break
        buf += chunk
    return buf


class FakeDns:

    def __init__(self, mode="answer", ip="127.0.0.1"):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.05)
        self.addr = self.sock.getsockname()
        self.mode = mode
        self.ip = ip
        self.queries = []
        self.held = []
        self.lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    @staticmethod
    def _qname(data):
        labels, i = [], 12
        while data[i]:
            labels.append(data[i + 1:i + 1 + data[i]].decode())
            i += 1 + data[i]
        return ".".join(labels)

    def _loop(self):
        while not self._stop.is_set():
            try:
                data, peer = self.sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                return
            name = self._qname(data)
            with self.lock:
                self.queries.append(name)
                mode = self.mode
                if mode == "hold":
                    self.held.append((data, peer, name))
            if mode in ("answer", "nxdomain"):
                self._reply(data, peer, name, mode == "nxdomain")

    def _reply(self, data, peer, name, nx):
        if nx:
            resp = make_response(name, [], rcode=3)
        else:
            resp = make_response(name, [cname(name, "edge.test", 60), a("edge.test", self.ip, 60)])
        self.sock.sendto(data[:2] + resp[2:], peer)

    def release(self, mode="answer"):
        with self.lock:
            held, self.held = self.held, []
            self.mode = mode
        for data, peer, name in held:
            self._reply(data, peer, name, mode == "nxdomain")

    def count(self, name=None):
        with self.lock:
            return len([q for q in self.queries if name is None or q == name])

    def close(self):
        self._stop.set()
        self._thread.join(1)
        self.sock.close()


class EchoServer:

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(64)
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            try:
                conn.sendall(b"hi")
            except OSError:
                pass
            conn.close()

    def close(self):
        self._stop.set()
        self._thread.join(1)
        self.sock.close()


class ProxyThread:

    def __init__(self, resolver, credentials=None):
        self.proxy = Proxy(0, resolver, credentials)
        self.port = self.proxy.lsock.getsockname()[1]
        threading.Thread(target=self.proxy.run, daemon=True).start()

    def waiters(self, name):
        q = self.proxy.inflight.get(name)
        return len(q.waiters) if q else 0


def start_request(proxy_port, host, dst_port):
    c = socket.create_connection(("127.0.0.1", proxy_port), timeout=5)
    c.sendall(b"\x05\x01\x00")
    assert recv_exact(c, 2) == b"\x05\x00"
    h = host.encode()
    c.sendall(b"\x05\x01\x00\x03" + bytes([len(h)]) + h + struct.pack("!H", dst_port))
    return c


def finish_request(c):
    rep = recv_exact(c, 10)
    if len(rep) != 10:
        return None, b""
    return rep[1], (recv_exact(c, 2) if rep[1] == 0 else b"")


def abort(sock):
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    sock.close()


class EofEchoServer:

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(16)
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    @staticmethod
    def _serve(conn):
        conn.settimeout(5)
        data = b""
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            conn.sendall(data)
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self._stop.set()
        self.sock.close()


class FlakyUdp:

    def __init__(self, real, error, times=None, fail_if=None):
        self._real = real
        self._error = error
        self._times = times
        self._fail_if = fail_if  
        self.calls = 0
        self.failed = 0

    def sendto(self, *args):
        self.calls += 1
        if self._fail_if is not None:
            fail = self._fail_if(self.calls)
        else:
            fail = self._times is None or self.failed < self._times
        if fail:
            self.failed += 1
            raise self._error
        return self._real.sendto(*args)

    def __getattr__(self, name):
        return getattr(self._real, name)


class FlakyListener:

    def __init__(self, real, error=None):
        self._real = real
        self._error = error or OSError(24, "Too many open files")
        self.failing = True
        self.calls = 0

    def accept(self):
        self.calls += 1
        if self.failing:
            raise self._error
        return self._real.accept()

    def __getattr__(self, name):
        return getattr(self._real, name)
