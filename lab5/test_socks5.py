import unittest

import socks5
from socks5 import ProtocolError


def auth_msg(user, password):
    return bytes([1, len(user)]) + user + bytes([len(password)]) + password


class GreetingTests(unittest.TestCase):
    def test_parse_returns_offered_methods(self):
        self.assertEqual(socks5.parse_greeting(b"\x05\x02\x00\x02"), (4, b"\x00\x02"))
        self.assertEqual(socks5.parse_greeting(bytearray(b"\x05\x01\x02extra")), (3, b"\x02"))

    def test_incomplete_and_bad_version(self):
        for part in (b"", b"\x05", b"\x05\x02\x00"):
            self.assertIsNone(socks5.parse_greeting(part))
        with self.assertRaises(ProtocolError):
            socks5.parse_greeting(b"\x04\x01\x00")

    def test_select_method(self):
        sel = socks5.select_method
        self.assertEqual(sel(b"\x00", False), socks5.METHOD_NO_AUTH)
        self.assertEqual(sel(b"\x00\x02", False), socks5.METHOD_NO_AUTH)
        self.assertEqual(sel(b"\x02", False), socks5.METHOD_NONE_ACCEPTABLE)
        self.assertEqual(sel(b"\x02", True), socks5.METHOD_USERPASS)
        self.assertEqual(sel(b"\x00\x02", True), socks5.METHOD_USERPASS)
        self.assertEqual(sel(b"\x00", True), socks5.METHOD_NONE_ACCEPTABLE)  
        self.assertEqual(sel(b"", True), socks5.METHOD_NONE_ACCEPTABLE)

    def test_greeting_reply(self):
        self.assertEqual(socks5.greeting_reply(0x02), b"\x05\x02")
        self.assertEqual(socks5.greeting_reply(0xFF), b"\x05\xff")


class AuthRequestTests(unittest.TestCase):
    def test_complete_message(self):
        msg = auth_msg(b"alice", b"s3cret")
        self.assertEqual(socks5.parse_auth_request(msg), (len(msg), b"alice", b"s3cret"))

    def test_every_proper_prefix_is_incomplete(self):
        msg = auth_msg(b"alice", b"s3cret")
        for n in range(len(msg)):
            self.assertIsNone(socks5.parse_auth_request(msg[:n]), n)

    def test_trailing_bytes_are_not_consumed(self):
        msg = auth_msg(b"u", b"p")
        used, user, password = socks5.parse_auth_request(bytearray(msg + b"\x05\x01\x00"))
        self.assertEqual((used, user, password), (len(msg), b"u", b"p"))

    def test_wrong_version_closes_silently(self):
        with self.assertRaises(ProtocolError) as cm:
            socks5.parse_auth_request(b"\x05\x01a\x01b")
        self.assertIsNone(cm.exception.rep)

    def test_zero_and_max_length_fields(self):
        self.assertEqual(socks5.parse_auth_request(b"\x01\x00\x00"), (3, b"", b""))
        big = auth_msg(b"u" * 255, b"p" * 255)
        self.assertEqual(socks5.parse_auth_request(big), (len(big), b"u" * 255, b"p" * 255))

    def test_reply(self):
        self.assertEqual(socks5.auth_reply(True), b"\x01\x00")
        self.assertEqual(socks5.auth_reply(False), b"\x01\x01")


if __name__ == "__main__":
    unittest.main()
