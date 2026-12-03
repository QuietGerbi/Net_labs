import errno
import ipaddress
import random
import selectors
import socket
import struct

import config
import dns_message
from dns_cache import DnsCache
import socks5
from errors import CONNECT_IN_PROGRESS, rep_for_errno
from session import (Session, DnsQuery, GREETING, AUTH, REQUEST, RESOLVING, CONNECTING, RELAY, CLOSING)
from timers import Timers

EV_R = selectors.EVENT_READ
EV_W = selectors.EVENT_WRITE

_LISTEN = object()
_DNS = object()


_DNS_SEND_TRANSIENT = {errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR, errno.ENOBUFS, errno.ENOMEM}


_ACCEPT_BENIGN = {errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR, errno.ECONNABORTED, errno.EPROTO}


class _AcceptTicker:
    __slots__ = ("timer_entry", "closed")

    def __init__(self):
        self.timer_entry = None
        self.closed = False


class Proxy:
    def __init__(self, port, resolver, credentials=None):
        self.resolver = resolver
        self.credentials = credentials  
        self.sel = selectors.DefaultSelector()
        self.timers = Timers()
        self.pending = {}   
        self.inflight = {}  
        self.cache = DnsCache(config.DNS_CACHE_SIZE, config.DNS_CACHE_MAX_TTL)
        self.accept_paused = False
        self.accept_ticker = _AcceptTicker()

        self.lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.lsock.bind(("0.0.0.0", port))
        self.lsock.listen(config.LISTEN_BACKLOG)
        self.lsock.setblocking(False)
        self.sel.register(self.lsock, EV_R, _LISTEN)

        self.dsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.dsock.setblocking(False)
        self.sel.register(self.dsock, EV_R, _DNS)

    def run(self):
        while True:
            for key, mask in self.sel.select(self.timers.next_timeout()):
                data = key.data
                if data is _LISTEN:
                    self.on_accept()
                elif data is _DNS:
                    self.on_dns()
                else:
                    s, is_client = data
                    if s.closed:
                        continue
                    try:
                        if is_client:
                            self.on_client(s, mask)
                        else:
                            self.on_remote(s, mask)
                    except Exception:
                        self.close(s)
            self.run_timers()

    def run_timers(self):
        for s in self.timers.pop_expired():
            try:
                self.on_timeout(s)
            except Exception:
                self.fail_timer_owner(s)

    def fail_timer_owner(self, s):
        if s is self.accept_ticker:


            self.timers.set(s, config.ACCEPT_RETRY_DELAY)
        elif isinstance(s, DnsQuery):
            self.fail_query(s, socks5.REP_FAIL)
        else:
            self.close(s)

    def on_timeout(self, s):
        if s is self.accept_ticker:
            self.resume_accept()
        elif isinstance(s, DnsQuery):
            self.on_dns_timeout(s)
        elif s.state in (GREETING, AUTH, REQUEST, CLOSING):
            self.close(s)
        elif s.state == CONNECTING:
            s.last_rep = socks5.REP_HOST
            self.drop_remote(s)
            self.connect_next(s)

    def on_accept(self):
        for _ in range(64):
            try:
                conn, _ = self.lsock.accept()
            except OSError as e:
                if e.errno in (errno.ECONNABORTED, errno.EPROTO):
                    continue  
                if e.errno not in _ACCEPT_BENIGN:
                    self.pause_accept()  
                return
            s = None
            try:
                conn.setblocking(False)
            except OSError:
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            try:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            try:
                s = Session(conn)
                self.timers.set(s, config.HANDSHAKE_TIMEOUT)
                self.update(s)
            except Exception:
                if s is not None:
                    self.close(s)
                else:
                    try:
                        conn.close()
                    except OSError:
                        pass

    def pause_accept(self):
        if self.accept_paused:
            return
        self.accept_paused = True
        try:
            self.sel.unregister(self.lsock)
        except (KeyError, ValueError, OSError):
            pass
        self.timers.set(self.accept_ticker, config.ACCEPT_RETRY_DELAY)

    def resume_accept(self):
        if not self.accept_paused:
            return
        try:
            self.sel.register(self.lsock, EV_R, _LISTEN)
        except KeyError:
            pass  
        except (OSError, ValueError):

            self.timers.set(self.accept_ticker, config.ACCEPT_RETRY_DELAY)
            return
        self.accept_paused = False
        self.timers.cancel(self.accept_ticker)

    @staticmethod
    def client_events(s):
        ev = 0
        if s.state in (GREETING, AUTH, REQUEST):
            ev |= EV_R
        elif s.state in (RESOLVING, CONNECTING) and not s.c_eof and len(s.c2r) < config.BUF_SIZE:
            ev |= EV_R
        elif s.state == RELAY and not s.c_eof and len(s.c2r) < config.BUF_SIZE:
            ev |= EV_R
        if s.r2c:
            ev |= EV_W
        return ev

    @staticmethod
    def remote_events(s):
        if s.rsock is None:
            return 0
        if s.state == CONNECTING:
            return EV_W
        ev = 0
        if s.state == RELAY:
            if not s.r_eof and len(s.r2c) < config.BUF_SIZE:
                ev |= EV_R
            if s.c2r:
                ev |= EV_W
        return ev

    def _sync(self, sock, cur, want, data):
        if want == cur:
            return cur
        if want == 0:
            self.sel.unregister(sock)
        elif cur == 0:
            self.sel.register(sock, want, data)
        else:
            self.sel.modify(sock, want, data)
        return want

    def update(self, s):
        if s.closed:
            return
        s.cmask = self._sync(s.csock, s.cmask, self.client_events(s), (s, True))
        if s.rsock is not None:
            s.rmask = self._sync(s.rsock, s.rmask, self.remote_events(s), (s, False))

    def drop_remote(self, s):
        if s.rsock is None:
            return
        if s.rmask:
            try:
                self.sel.unregister(s.rsock)
            except Exception:
                pass
        s.rmask = 0
        try:
            s.rsock.close()
        except OSError:
            pass
        s.rsock = None

    def close(self, s):
        if s.closed:
            return
        s.closed = True
        self.timers.cancel(s)
        if s.query is not None:
            self.detach(s)
        self.drop_remote(s)
        if s.cmask:
            try:
                self.sel.unregister(s.csock)
            except Exception:
                pass
        s.cmask = 0
        try:
            s.csock.close()
        except OSError:
            pass
        s.c2r.clear()
        s.r2c.clear()
        if self.accept_paused:  
            self.resume_accept()

    def on_client(self, s, mask):
        if mask & EV_R:
            if s.state in (GREETING, AUTH, REQUEST):
                self.read_handshake(s)
            elif s.state in (RESOLVING, CONNECTING, RELAY):


                self.relay_read(s, True)
        if s.closed:
            return
        self.progress(s)

    def on_remote(self, s, mask):
        if s.state == CONNECTING:
            self.finish_connect(s)
            return
        if s.state == RELAY and mask & EV_R:
            self.relay_read(s, False)
        if s.closed:
            return
        self.progress(s)

    def read_handshake(self, s):
        try:
            data = s.csock.recv(config.HS_RECV_SIZE)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self.close(s)
            return
        if not data:
            self.close(s)
            return
        s.hs.extend(data)
        self.parse_handshake(s)

    def parse_handshake(self, s):
        hs = s.hs
        try:
            if s.state == GREETING:
                res = socks5.parse_greeting(hs)
                if res is None:
                    return
                used, methods = res
                del hs[:used]
                method = socks5.select_method(methods, self.credentials is not None)
                s.r2c.extend(socks5.greeting_reply(method))
                if method == socks5.METHOD_NONE_ACCEPTABLE:
                    s.state = CLOSING
                    self.timers.set(s, config.CLOSING_TIMEOUT)
                    return
                s.state = AUTH if method == socks5.METHOD_USERPASS else REQUEST
            if s.state == AUTH:
                res = socks5.parse_auth_request(hs)
                if res is None:
                    return
                used, user, password = res
                del hs[:used]
                ok = self.credentials.check(user, password)
                s.r2c.extend(socks5.auth_reply(ok))
                if not ok:  
                    s.state = CLOSING
                    self.timers.set(s, config.CLOSING_TIMEOUT)
                    return
                s.state = REQUEST
            res = socks5.parse_request(hs)
            if res is None:
                return
        except socks5.ProtocolError as e:
            if e.rep is None:
                self.close(s)
            else:
                self.reply_error(s, e.rep)
            return
        used, atyp, host, s.port = res
        del hs[:used]
        s.c2r.extend(hs)
        hs.clear()
        self.start_connect(s, atyp, host)

    def reply_error(self, s, rep):
        if s.closed:
            return
        self.timers.cancel(s)
        if s.query is not None:
            self.detach(s)
        self.drop_remote(s)
        s.r2c.extend(socks5.build_reply(rep))
        s.state = CLOSING
        self.timers.set(s, config.CLOSING_TIMEOUT)
        self.progress(s)

    def start_connect(self, s, atyp, host):
        if atyp == socks5.ATYP_IPV4:
            s.addrs = [host]
            self.connect_next(s)
            return
        try:
            name = dns_message.decode_hostname(host)
        except ValueError:
            self.reply_error(s, socks5.REP_HOST)
            return
        try:
            s.addrs = [str(ipaddress.IPv4Address(name))]
            self.connect_next(s)
            return
        except ValueError:
            pass
        try:
            qwire = dns_message.encode_name(name)
        except (ValueError, UnicodeError):
            self.reply_error(s, socks5.REP_HOST)
            return
        qname = name.rstrip(".").lower()
        cached = self.cache.get(qname)
        if cached:
            s.addrs = cached
            self.connect_next(s)
            return
        query = self.inflight.get(qname)
        is_new = query is None
        if is_new:
            query = self.new_query(qname, qwire)
            if query is None:
                self.reply_error(s, socks5.REP_FAIL)
                return
        s.state = RESOLVING
        s.query = query
        query.waiters[s] = None
        self.timers.cancel(s)  
        self.update(s)
        if is_new:
            self.send_dns(query)

    def new_query(self, qname, qwire):
        start_id = random.getrandbits(16)
        for offset in range(1 << 16):
            qid = (start_id + offset) & 0xFFFF
            if qid not in self.pending:
                break
        else:
            return None
        query = DnsQuery(qname, qwire, qid)
        self.pending[qid] = query
        self.inflight[qname] = query
        return query

    def finish_query(self, q):
        q.closed = True
        self.timers.cancel(q)
        self.pending.pop(q.qid, None)
        if self.inflight.get(q.qname) is q:
            del self.inflight[q.qname]
        waiters = list(q.waiters)
        q.waiters.clear()
        for w in waiters:
            w.query = None
        return waiters

    def detach(self, s):
        q = s.query
        s.query = None
        if q is None:
            return
        q.waiters.pop(s, None)
        if not q.waiters and not q.closed:
            self.finish_query(q)

    def send_dns(self, q):
        try:
            self.dsock.sendto(dns_message.build_query(q.qid, q.qwire), self.resolver)
        except OSError as e:
            if e.errno in _DNS_SEND_TRANSIENT and q.send_failures < config.DNS_SEND_RETRIES:

                q.send_failures += 1
                self.timers.set(q, config.DNS_SEND_RETRY_DELAY)
            else:
                self.fail_query(q, socks5.REP_HOST)
            return
        q.attempts += 1
        q.send_failures = 0  
        self.timers.set(q, config.DNS_TIMEOUT)

    def fail_query(self, q, rep):
        for w in self.finish_query(q):
            try:
                self.reply_error(w, rep)
            except Exception:
                self.close(w)  

    def on_dns_timeout(self, q):
        if q.closed:
            return
        if q.attempts < config.DNS_ATTEMPTS:
            self.send_dns(q)
            return
        self.fail_query(q, socks5.REP_HOST)

    def on_dns(self):
        for _ in range(256):
            try:
                data, addr = self.dsock.recvfrom(4096)
            except (BlockingIOError, InterruptedError):
                return
            except ConnectionError:
                continue
            except OSError:
                return
            if addr != self.resolver or len(data) < 2:
                continue
            (qid,) = struct.unpack("!H", data[:2])
            q = self.pending.get(qid)
            if q is None or q.closed:
                continue
            answer = dns_message.parse_response(data, q.qname)
            if answer is None:
                continue
            waiters = self.finish_query(q)
            if answer.addresses:
                self.cache.put(answer)
            for w in waiters:
                if w.closed or w.state != RESOLVING:
                    continue
                try:
                    if answer.addresses:
                        w.addrs = list(answer.addresses)
                        self.connect_next(w)
                    else:
                        self.reply_error(w, socks5.REP_HOST)
                except Exception:
                    self.close(w)

    def connect_next(self, s):
        while s.addrs:
            ip = s.addrs.pop(0)
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            except OSError as e:
                s.last_rep = rep_for_errno(e.errno or errno.EIO)
                self.reply_error(s, s.last_rep)
                return
            sock.setblocking(False)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            try:
                err = sock.connect_ex((ip, s.port))
            except OSError as e:
                err = e.errno or errno.EIO
            if err == 0:
                s.rsock = sock
                self.connected(s)
                return
            if err in CONNECT_IN_PROGRESS:
                s.rsock = sock
                s.state = CONNECTING
                self.timers.set(s, config.CONNECT_TIMEOUT)
                self.update(s)
                return
            s.last_rep = rep_for_errno(err)
            sock.close()
        self.reply_error(s, s.last_rep)

    def finish_connect(self, s):
        try:
            err = s.rsock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        except OSError as e:
            err = e.errno or errno.EIO
        if err == 0:
            self.connected(s)
        else:
            s.last_rep = rep_for_errno(err)
            self.drop_remote(s)
            self.connect_next(s)

    def connected(self, s):
        try:
            host, port = s.rsock.getsockname()[:2]
            reply = socks5.build_reply(socks5.REP_OK, host, port)
        except (OSError, ValueError):
            reply = socks5.build_reply(socks5.REP_OK)
        s.r2c.extend(reply)
        s.state = RELAY
        self.timers.cancel(s)
        self.progress(s)

    def relay_read(self, s, from_client):
        src, buf = (s.csock, s.c2r) if from_client else (s.rsock, s.r2c)
        remaining = config.BUF_SIZE - len(buf)
        if remaining <= 0:
            return
        try:
            data = src.recv(remaining)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self.close(s)
            return
        if data:
            buf.extend(data)
        elif from_client:
            s.c_eof = True
        else:
            s.r_eof = True

    def flush(self, s, to_client):
        sock, buf = (s.csock, s.r2c) if to_client else (s.rsock, s.c2r)
        if not buf or sock is None:
            return
        try:
            n = sock.send(buf)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self.close(s)
            return
        del buf[:n]

    @staticmethod
    def _shutdown_wr(sock):
        try:
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            return False
        return True

    def progress(self, s):
        if s.closed:
            return
        self.flush(s, True)
        if s.closed:
            return
        if s.state == RELAY:
            self.flush(s, False)
            if s.closed:
                return
            if s.c_eof and not s.c2r and not s.r_shut:
                s.r_shut = True
                if not self._shutdown_wr(s.rsock):
                    self.close(s)
                    return
            if s.r_eof and not s.r2c and not s.c_shut:
                s.c_shut = True
                if not self._shutdown_wr(s.csock):
                    self.close(s)
                    return
            if s.c_eof and s.r_eof and not s.c2r and not s.r2c:
                self.close(s)
                return
        elif s.state == CLOSING and not s.r2c:
            self._shutdown_wr(s.csock)  
            self.close(s)
            return
        self.update(s)
