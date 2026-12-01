import time
import unittest
from unittest import mock

import config
import errno
import socket

from proxy import Proxy
from session import Session, CONNECTING, RELAY, RESOLVING
from testutil import (EchoServer, EofEchoServer, FakeDns, FlakyListener, FlakyUdp, ProxyThread,
                      abort, finish_request, recv_exact, start_request, wait_until)

NAME = "www.test"


class ProxyDnsTestCase(unittest.TestCase):
    def setUp(self):
        self.dns = FakeDns()
        self.echo = EchoServer()
        self.proxy = ProxyThread(self.dns.addr)
        self.clients = []
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for c in self.clients:
            c.close()
        self.dns.close()
        self.echo.close()

    def connect(self, host=NAME):
        c = start_request(self.proxy.port, host, self.echo.port)
        self.clients.append(c)
        return c

    def waiters(self, name=NAME):
        return self.proxy.waiters(name)

    def assertIdle(self):
        self.assertTrue(wait_until(lambda: not self.proxy.proxy.inflight and not self.proxy.proxy.pending))


class CoalescingTests(ProxyDnsTestCase):
    def test_concurrent_clients_share_one_query(self):
        self.dns.mode = "hold"
        early = [self.connect() for _ in range(3)]
        self.assertTrue(wait_until(lambda: self.dns.count() == 1))
        self.assertTrue(wait_until(lambda: self.waiters() == 3))
        late = [self.connect() for _ in range(2)]  
        self.assertTrue(wait_until(lambda: self.waiters() == 5))
        self.assertEqual(self.dns.count(), 1)

        self.dns.release()
        for c in early + late:
            self.assertEqual(finish_request(c), (0, b"hi"))
        self.assertEqual(self.dns.count(), 1)
        self.assertIdle()

    def test_different_names_use_separate_queries(self):
        self.dns.mode = "hold"
        c1, c2 = self.connect("a.test"), self.connect("b.test")
        self.assertTrue(wait_until(lambda: self.dns.count() == 2))
        self.assertEqual((self.waiters("a.test"), self.waiters("b.test")), (1, 1))
        self.dns.release()
        self.assertEqual(finish_request(c1), (0, b"hi"))
        self.assertEqual(finish_request(c2), (0, b"hi"))
        self.assertEqual((self.dns.count("a.test"), self.dns.count("b.test")), (1, 1))

    def test_name_is_case_insensitive(self):
        self.dns.mode = "hold"
        c1, c2 = self.connect("WWW.Test"), self.connect("www.TEST")
        self.assertTrue(wait_until(lambda: self.waiters() == 2))
        self.assertEqual(self.dns.count(), 1)
        self.dns.release()
        self.assertEqual(finish_request(c1), (0, b"hi"))
        self.assertEqual(finish_request(c2), (0, b"hi"))

    def test_result_is_cached_after_shared_query(self):
        self.dns.mode = "hold"
        pair = [self.connect(), self.connect()]
        self.assertTrue(wait_until(lambda: self.waiters() == 2))
        self.dns.release()
        for c in pair:
            self.assertEqual(finish_request(c), (0, b"hi"))
        self.dns.mode = "silent"
        self.assertEqual(finish_request(self.connect()), (0, b"hi"))  
        self.assertEqual(self.dns.count(), 1)


class IndependentCancellationTests(ProxyDnsTestCase):
    def test_one_client_leaves_others_still_served(self):
        self.dns.mode = "hold"
        clients = [self.connect() for _ in range(3)]
        self.assertTrue(wait_until(lambda: self.waiters() == 3))

        abort(clients[0])
        self.assertTrue(wait_until(lambda: self.waiters() == 2))
        self.assertIn(NAME, self.proxy.proxy.inflight)  

        self.dns.release()
        self.assertEqual(finish_request(clients[1]), (0, b"hi"))
        self.assertEqual(finish_request(clients[2]), (0, b"hi"))
        self.assertEqual(self.dns.count(), 1)

    def test_all_clients_leave_query_is_dropped(self):
        self.dns.mode = "hold"
        pair = [self.connect(), self.connect()]
        self.assertTrue(wait_until(lambda: self.waiters() == 2))
        for c in pair:
            abort(c)
        self.assertIdle()

        self.dns.release()  
        self.assertEqual(finish_request(self.connect()), (0, b"hi"))
        self.assertEqual(self.dns.count(), 2)

    def test_client_leaving_does_not_extend_or_reset_retries(self):
        with mock.patch.object(config, "DNS_TIMEOUT", 0.2):
            self.dns.mode = "silent"
            stay, leave = self.connect(), self.connect()
            self.assertTrue(wait_until(lambda: self.waiters() == 2))
            abort(leave)
            self.assertTrue(wait_until(lambda: self.waiters() == 1))
            self.assertEqual(finish_request(stay), (4, b""))
            self.assertEqual(self.dns.count(), config.DNS_ATTEMPTS)

    @mock.patch.object(config, "HANDSHAKE_TIMEOUT", 0.2)
    def test_waiting_client_not_killed_by_handshake_timer(self):
        self.dns.mode = "hold"
        c = self.connect()
        self.assertTrue(wait_until(lambda: self.waiters() == 1))
        time.sleep(0.5)  
        self.assertEqual(self.waiters(), 1)
        self.dns.release()
        self.assertEqual(finish_request(c), (0, b"hi"))


class FailureTests(ProxyDnsTestCase):
    @mock.patch.object(config, "DNS_TIMEOUT", 0.2)
    def test_timeout_is_shared_three_attempts_total(self):
        self.dns.mode = "silent"
        pair = [self.connect(), self.connect()]
        for c in pair:
            self.assertEqual(finish_request(c), (4, b""))
        time.sleep(0.5)
        self.assertEqual(self.dns.count(), config.DNS_ATTEMPTS)  
        self.assertIdle()

    @mock.patch.object(config, "DNS_TIMEOUT", 0.3)
    def test_late_joiner_shares_attempt_counter(self):
        self.dns.mode = "silent"
        first = self.connect()
        self.assertTrue(wait_until(lambda: self.dns.count() == 2))  
        second = self.connect()
        self.assertEqual(finish_request(second), (4, b""))
        self.assertEqual(finish_request(first), (4, b""))
        self.assertEqual(self.dns.count(), config.DNS_ATTEMPTS)

    def test_nxdomain_goes_to_all_waiters_and_is_not_cached(self):
        self.dns.mode = "hold"
        pair = [self.connect(), self.connect()]
        self.assertTrue(wait_until(lambda: self.waiters() == 2))
        self.dns.release("nxdomain")
        for c in pair:
            self.assertEqual(finish_request(c), (4, b""))
        self.assertEqual(self.dns.count(), 1)
        self.assertEqual(finish_request(self.connect()), (4, b""))
        self.assertEqual(self.dns.count(), 2)  
        self.assertIdle()

    def test_failure_does_not_affect_other_names(self):
        self.dns.mode = "hold"
        ok, bad = self.connect("ok.test"), self.connect("bad.test")
        self.assertTrue(wait_until(lambda: self.dns.count() == 2))
        with self.dns.lock:
            held, self.dns.held = self.dns.held, []
            self.dns.mode = "answer"
        for data, peer, name in held:
            self.dns._reply(data, peer, name, name == "bad.test")
        self.assertEqual(finish_request(ok), (0, b"hi"))
        self.assertEqual(finish_request(bad), (4, b""))


class HalfCloseTests(ProxyDnsTestCase):
    def setUp(self):
        super().setUp()
        self.eof_echo = EofEchoServer()
        self.addCleanup(self.eof_echo.close)

    def request(self):
        c = start_request(self.proxy.port, NAME, self.eof_echo.port)
        self.clients.append(c)
        return c

    def test_eof_while_resolving_does_not_close_session(self):
        self.dns.mode = "hold"
        c = self.request()
        self.assertTrue(wait_until(lambda: self.waiters() == 1))
        query = self.proxy.proxy.inflight[NAME]
        c.sendall(b"ping")
        c.shutdown(socket.SHUT_WR)  
        self.assertTrue(wait_until(lambda: all(w.c_eof for w in query.waiters)))
        self.assertEqual(self.waiters(), 1)  

        self.dns.release()
        rep = recv_exact(c, 10)
        self.assertEqual(rep[1], 0)
        self.assertEqual(recv_exact(c, 4), b"ping")  

    def test_eof_while_resolving_then_failure_gets_error_reply(self):
        self.dns.mode = "hold"
        c = self.request()
        self.assertTrue(wait_until(lambda: self.waiters() == 1))
        c.shutdown(socket.SHUT_WR)
        self.dns.release("nxdomain")
        self.assertEqual(finish_request(c), (4, b""))


class DnsSendErrorTests(ProxyDnsTestCase):
    def flaky(self, error, times=None):
        flaky = FlakyUdp(self.proxy.proxy.dsock, error, times)
        self.proxy.proxy.dsock = flaky
        return flaky

    @mock.patch.object(config, "DNS_SEND_RETRY_DELAY", 0.05)
    def test_transient_send_error_is_retried_and_not_counted(self):
        flaky = self.flaky(BlockingIOError(errno.EAGAIN, "full"), times=2)
        self.assertEqual(finish_request(self.connect()), (0, b"hi"))
        self.assertEqual(flaky.failed, 2)
        self.assertEqual(self.dns.count(), 1)

    @mock.patch.object(config, "DNS_SEND_RETRY_DELAY", 0.05)
    @mock.patch.object(config, "DNS_TIMEOUT", 0.2)
    def test_failed_sends_do_not_consume_attempts(self):
        self.flaky(BlockingIOError(errno.EAGAIN, "full"), times=2)
        self.dns.mode = "silent"
        self.assertEqual(finish_request(self.connect()), (4, b""))
        self.assertEqual(self.dns.count(), config.DNS_ATTEMPTS)  

    def test_persistent_send_error_fails_fast(self):
        self.flaky(OSError(errno.ENETUNREACH, "unreachable"))
        started = time.monotonic()
        self.assertEqual(finish_request(self.connect()), (4, b""))
        self.assertLess(time.monotonic() - started, 1.5)  
        self.assertEqual(self.dns.count(), 0)
        self.assertIdle()

    @mock.patch.object(config, "DNS_SEND_RETRIES", 2)
    @mock.patch.object(config, "DNS_SEND_RETRY_DELAY", 0.05)
    def test_transient_errors_are_bounded(self):
        flaky = self.flaky(BlockingIOError(errno.EAGAIN, "full"))
        self.assertEqual(finish_request(self.connect()), (4, b""))
        self.assertEqual(flaky.failed, config.DNS_SEND_RETRIES + 1)
        self.assertEqual(self.dns.count(), 0)

    @mock.patch.object(config, "DNS_SEND_RETRIES", 2)
    @mock.patch.object(config, "DNS_SEND_RETRY_DELAY", 0.05)
    @mock.patch.object(config, "DNS_TIMEOUT", 0.15)
    def test_send_failures_are_counted_per_attempt(self):


        flaky = FlakyUdp(self.proxy.proxy.dsock, BlockingIOError(errno.EAGAIN, "full"),
                         fail_if=lambda n: n % 3 != 0)
        self.proxy.proxy.dsock = flaky
        self.dns.mode = "silent"
        self.assertEqual(finish_request(self.connect()), (4, b""))
        self.assertEqual(self.dns.count(), config.DNS_ATTEMPTS)
        self.assertGreater(flaky.failed, config.DNS_SEND_RETRIES)


class AcceptExhaustionTests(ProxyDnsTestCase):
    @mock.patch.object(config, "ACCEPT_RETRY_DELAY", 0.1)
    def test_emfile_does_not_spin_and_recovers(self):
        listener = FlakyListener(self.proxy.proxy.lsock)
        self.proxy.proxy.lsock = listener
        c = socket.create_connection(("127.0.0.1", self.proxy.port), timeout=5)
        self.clients.append(c)
        self.assertTrue(wait_until(lambda: self.proxy.proxy.accept_paused))
        time.sleep(0.6)

        self.assertLess(listener.calls, 20)

        listener.failing = False
        c.sendall(b"\x05\x01\x00")
        self.assertEqual(recv_exact(c, 2), b"\x05\x00")
        c.sendall(b"\x05\x01\x00\x01\x7f\x00\x00\x01" + self.echo.port.to_bytes(2, "big"))
        self.assertEqual(finish_request(c), (0, b"hi"))
        self.assertFalse(self.proxy.proxy.accept_paused)


class ProxyUnitTests(unittest.TestCase):

    def setUp(self):
        self.proxy = Proxy(0, ("127.0.0.1", 9))
        self.socks = []
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for s in self.socks:
            s.close()
        self.proxy.sel.close()
        self.proxy.lsock.close()
        self.proxy.dsock.close()

    def pair(self):
        cl, ps = socket.socketpair()
        ps.setblocking(False)
        self.socks += [cl, ps]
        return cl, ps

    def test_eof_while_connecting_is_half_close(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        remote = socket.create_connection(srv.getsockname())
        accepted, _ = srv.accept()
        remote.setblocking(False)
        self.socks += [srv, remote, accepted]
        cl, ps = self.pair()

        s = Session(ps)
        s.state = CONNECTING
        s.rsock = remote
        cl.sendall(b"ping")
        cl.shutdown(socket.SHUT_WR)
        self.proxy.on_client(s, 1)  
        self.proxy.on_client(s, 1)  
        self.assertFalse(s.closed)
        self.assertTrue(s.c_eof)
        self.assertEqual(bytes(s.c2r), b"ping")

        self.proxy.finish_connect(s)  
        self.assertEqual(s.state, RELAY)
        accepted.settimeout(2)
        self.assertEqual(recv_exact(accepted, 4), b"ping")
        self.assertEqual(accepted.recv(1), b"")  
        self.assertEqual(recv_exact(cl, 10)[1], 0)  
        self.proxy.close(s)

    def test_shutdown_error_closes_session(self):
        cl, ps = self.pair()
        s = Session(ps)
        s.state = RELAY
        s.rsock = socket.socket()  
        s.rsock.setblocking(False)
        s.c_eof = True
        self.proxy.progress(s)
        self.assertTrue(s.closed)

    def test_close_resumes_paused_accept(self):
        fd = self.proxy.lsock.fileno()
        self.proxy.pause_accept()
        self.assertTrue(self.proxy.accept_paused)
        self.assertNotIn(fd, self.proxy.sel.get_map())
        self.assertIsNotNone(self.proxy.timers.next_timeout())  
        _, ps = self.pair()
        self.proxy.close(Session(ps))  
        self.assertFalse(self.proxy.accept_paused)
        self.assertIn(fd, self.proxy.sel.get_map())
        self.assertIsNone(self.proxy.timers.next_timeout())

    def test_resume_accept_failure_stays_paused_and_retries(self):
        fd = self.proxy.lsock.fileno()
        self.proxy.pause_accept()
        with mock.patch.object(self.proxy.sel, "register", side_effect=OSError(errno.ENOMEM, "x")):
            self.proxy.resume_accept()
        self.assertTrue(self.proxy.accept_paused)  
        self.assertNotIn(fd, self.proxy.sel.get_map())
        self.assertIsNotNone(self.proxy.timers.next_timeout())  
        self.proxy.resume_accept()  
        self.assertFalse(self.proxy.accept_paused)
        self.assertIn(fd, self.proxy.sel.get_map())
        self.assertIsNone(self.proxy.timers.next_timeout())

    def test_accept_ticker_error_does_not_crash_proxy(self):
        self.proxy.pause_accept()
        ticker = self.proxy.accept_ticker
        self.proxy.timers.set(ticker, 0)
        with mock.patch.object(self.proxy, "resume_accept", side_effect=RuntimeError("boom")):
            self.proxy.run_timers()  
        self.assertTrue(self.proxy.accept_paused)
        self.assertIsNotNone(ticker.timer_entry)  

    def test_fail_query_isolates_errors_between_waiters(self):
        query = self.proxy.new_query("x.test", b"")
        sessions = []
        for _ in range(3):
            _, ps = self.pair()
            s = Session(ps)
            s.state = RESOLVING
            s.query = query
            query.waiters[s] = None
            sessions.append(s)
        replied = []

        def reply_error(s, rep):
            if s is sessions[0]:
                raise RuntimeError("boom")
            replied.append((s, rep))

        with mock.patch.object(self.proxy, "reply_error", side_effect=reply_error):
            self.proxy.fail_query(query, 4)
        self.assertEqual([s for s, _ in replied], sessions[1:])  
        self.assertTrue(sessions[0].closed)  
        self.assertEqual(self.proxy.inflight, {})
        self.assertEqual(self.proxy.pending, {})


if __name__ == "__main__":
    unittest.main()
