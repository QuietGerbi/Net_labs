import socket
import struct
import time
import unittest
from unittest import mock

import config
from auth import Credentials
from testutil import EchoServer, FakeDns, ProxyThread, finish_request, recv_exact

GREET_BOTH = b"\x05\x02\x00\x02"   
GREET_USERPASS = b"\x05\x01\x02"
GREET_NOAUTH = b"\x05\x01\x00"


def auth_msg(user, password):
    return bytes([1, len(user)]) + user + bytes([len(password)]) + password


def creds():
    return Credentials([(b"alice", b"s3cret"), (b"bob", b"hunter2")])


class AuthTestCase(unittest.TestCase):
    credentials = staticmethod(creds)

    def setUp(self):
        self.dns = FakeDns()
        self.echo = EchoServer()
        self.proxy = ProxyThread(self.dns.addr, self.credentials())
        self.clients = []
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for c in self.clients:
            c.close()
        self.dns.close()
        self.echo.close()

    def client(self):
        c = socket.create_connection(("127.0.0.1", self.proxy.port), timeout=5)
        self.clients.append(c)
        return c

    def request_ipv4(self):
        return b"\x05\x01\x00\x01\x7f\x00\x00\x01" + struct.pack("!H", self.echo.port)

    def request_domain(self, name="www.test"):
        h = name.encode()
        return b"\x05\x01\x00\x03" + bytes([len(h)]) + h + struct.pack("!H", self.echo.port)

    def login(self, user=b"alice", password=b"s3cret"):
        c = self.client()
        c.sendall(GREET_BOTH)
        self.assertEqual(recv_exact(c, 2), b"\x05\x02")
        c.sendall(auth_msg(user, password))
        return c

    def assertClosed(self, c):
        try:
            data = c.recv(1)
        except ConnectionResetError:
            return
        self.assertEqual(data, b"")


class AuthEnabledTests(AuthTestCase):
    def test_login_then_connect(self):
        c = self.login()
        self.assertEqual(recv_exact(c, 2), b"\x01\x00")
        c.sendall(self.request_ipv4())
        self.assertEqual(finish_request(c), (0, b"hi"))

    def test_second_user(self):
        c = self.login(b"bob", b"hunter2")
        self.assertEqual(recv_exact(c, 2), b"\x01\x00")
        c.sendall(self.request_ipv4())
        self.assertEqual(finish_request(c), (0, b"hi"))

    def test_domain_after_login_goes_through_dns(self):
        c = self.login()
        self.assertEqual(recv_exact(c, 2), b"\x01\x00")
        c.sendall(self.request_domain())
        self.assertEqual(finish_request(c), (0, b"hi"))
        self.assertEqual(self.dns.count(), 1)

    def test_wrong_password_is_rejected_and_closed(self):
        c = self.login(password=b"wrong")
        self.assertEqual(recv_exact(c, 2), b"\x01\x01")
        self.assertClosed(c)

    def test_other_users_password_is_rejected(self):
        c = self.login(b"alice", b"hunter2")
        self.assertEqual(recv_exact(c, 2), b"\x01\x01")
        self.assertClosed(c)

    def test_unknown_and_empty_user_are_rejected(self):
        for user, password in ((b"mallory", b"s3cret"), (b"", b"")):
            c = self.login(user, password)
            self.assertEqual(recv_exact(c, 2), b"\x01\x01")
            self.assertClosed(c)

    def test_failed_login_never_reaches_target(self):
        c = self.login(password=b"wrong")
        c.sendall(self.request_ipv4())  
        self.assertEqual(recv_exact(c, 2), b"\x01\x01")
        self.assertClosed(c)

    def test_no_auth_only_client_is_refused(self):
        c = self.client()
        c.sendall(GREET_NOAUTH)
        self.assertEqual(recv_exact(c, 2), b"\x05\xff")
        self.assertClosed(c)

    def test_request_instead_of_credentials_closes_silently(self):
        c = self.client()
        c.sendall(GREET_BOTH)
        self.assertEqual(recv_exact(c, 2), b"\x05\x02")
        c.sendall(self.request_ipv4())  
        self.assertClosed(c)

    def test_wrong_subnegotiation_version_closes_silently(self):
        c = self.client()
        c.sendall(GREET_BOTH)
        self.assertEqual(recv_exact(c, 2), b"\x05\x02")
        c.sendall(b"\x02\x01a\x01b")
        self.assertClosed(c)

    def test_fragmented_credentials(self):
        c = self.client()
        c.sendall(GREET_USERPASS)
        self.assertEqual(recv_exact(c, 2), b"\x05\x02")
        for b in auth_msg(b"alice", b"s3cret"):
            c.sendall(bytes([b]))
            time.sleep(0.01)
        self.assertEqual(recv_exact(c, 2), b"\x01\x00")

    def test_pipelined_greeting_auth_and_request(self):
        c = self.client()
        c.sendall(GREET_BOTH + auth_msg(b"alice", b"s3cret") + self.request_ipv4())
        self.assertEqual(recv_exact(c, 2), b"\x05\x02")
        self.assertEqual(recv_exact(c, 2), b"\x01\x00")
        self.assertEqual(finish_request(c), (0, b"hi"))

    @mock.patch.object(config, "HANDSHAKE_TIMEOUT", 0.2)
    def test_handshake_timer_covers_auth_state(self):
        c = self.client()
        c.sendall(GREET_BOTH)
        self.assertEqual(recv_exact(c, 2), b"\x05\x02")
        started = time.monotonic()
        self.assertClosed(c)  
        self.assertLess(time.monotonic() - started, 2)


class AuthDisabledTests(AuthTestCase):
    credentials = staticmethod(lambda: None)

    def test_offering_both_methods_still_picks_no_auth(self):
        c = self.client()
        c.sendall(GREET_BOTH)
        self.assertEqual(recv_exact(c, 2), b"\x05\x00")
        c.sendall(self.request_ipv4())
        self.assertEqual(finish_request(c), (0, b"hi"))

    def test_userpass_only_client_is_refused(self):
        c = self.client()
        c.sendall(GREET_USERPASS)
        self.assertEqual(recv_exact(c, 2), b"\x05\xff")
        self.assertClosed(c)


if __name__ == "__main__":
    unittest.main()
