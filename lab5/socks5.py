import socket
import struct

VER = 5
METHOD_NO_AUTH = 0x00
METHOD_USERPASS = 0x02
METHOD_NONE_ACCEPTABLE = 0xFF
AUTH_VER = 0x01  
CMD_CONNECT = 0x01
ATYP_IPV4 = 0x01
ATYP_DOMAIN = 0x03

REP_OK = 0x00
REP_FAIL = 0x01
REP_NETWORK = 0x03
REP_HOST = 0x04
REP_REFUSED = 0x05
REP_TTL = 0x06
REP_CMD = 0x07
REP_ATYP = 0x08


class ProtocolError(Exception):

    def __init__(self, rep=None):
        super().__init__(rep)
        self.rep = rep


def parse_greeting(buf):
    if len(buf) < 2:
        return None
    if buf[0] != VER:
        raise ProtocolError()
    n = buf[1]
    if len(buf) < 2 + n:
        return None
    return 2 + n, bytes(buf[2:2 + n])


def parse_request(buf):
    if len(buf) < 4:
        return None
    if buf[0] != VER:
        raise ProtocolError()
    if buf[2] != 0x00:
        raise ProtocolError(REP_FAIL)
    if buf[1] != CMD_CONNECT:
        raise ProtocolError(REP_CMD)
    atyp = buf[3]
    if atyp == ATYP_IPV4:
        need = 10
    elif atyp == ATYP_DOMAIN:
        if len(buf) < 5:
            return None
        need = 7 + buf[4]
    else:
        raise ProtocolError(REP_ATYP)
    if len(buf) < need:
        return None
    (port,) = struct.unpack("!H", bytes(buf[need - 2:need]))
    if atyp == ATYP_IPV4:
        host = socket.inet_ntoa(bytes(buf[4:8]))
    else:
        host = bytes(buf[5:5 + buf[4]])
    return need, atyp, host, port


def select_method(methods, require_auth):
    wanted = METHOD_USERPASS if require_auth else METHOD_NO_AUTH
    return wanted if wanted in methods else METHOD_NONE_ACCEPTABLE


def greeting_reply(method):
    return bytes([VER, method])


def parse_auth_request(buf):
    if len(buf) < 2:
        return None
    if buf[0] != AUTH_VER:
        raise ProtocolError()
    ulen = buf[1]
    if len(buf) < 3 + ulen:  
        return None
    plen = buf[2 + ulen]
    need = 3 + ulen + plen
    if len(buf) < need:
        return None
    return need, bytes(buf[2:2 + ulen]), bytes(buf[3 + ulen:need])


def auth_reply(ok):
    return bytes([AUTH_VER, 0x00 if ok else 0x01])


def build_reply(rep, ip="0.0.0.0", port=0):
    return bytes([VER, rep, 0x00, ATYP_IPV4]) + socket.inet_aton(ip) + struct.pack("!H", port)
