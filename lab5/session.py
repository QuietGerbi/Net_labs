GREETING, AUTH, REQUEST, RESOLVING, CONNECTING, RELAY, CLOSING = range(7)


class Session:
    __slots__ = ("csock", "rsock", "state", "hs", "c2r", "r2c", "c_eof", "r_eof",
                 "c_shut", "r_shut", "closed", "cmask", "rmask", "timer_entry",
                 "port", "addrs", "query", "last_rep")

    def __init__(self, csock):
        self.csock = csock
        self.rsock = None
        self.state = GREETING
        self.hs = bytearray()
        self.c2r = bytearray()
        self.r2c = bytearray()
        self.c_eof = self.r_eof = False
        self.c_shut = self.r_shut = False
        self.closed = False
        self.cmask = 0
        self.rmask = 0
        self.timer_entry = None
        self.port = 0
        self.addrs = []
        self.query = None
        self.last_rep = 0x01


class DnsQuery:
    __slots__ = ("qname", "qwire", "qid", "attempts", "waiters", "send_failures", "timer_entry", "closed")

    def __init__(self, qname, qwire, qid):
        self.qname = qname
        self.qwire = qwire
        self.qid = qid
        self.attempts = 0
        self.waiters = {}
        self.send_failures = 0
        self.timer_entry = None
        self.closed = False
