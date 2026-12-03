import hmac
import os
import tempfile
import unittest
from unittest import mock

import auth
from auth import Credentials


class ParsePairTests(unittest.TestCase):
    def test_basic_and_colon_in_password(self):
        self.assertEqual(auth.parse_pair("alice:s3cret"), (b"alice", b"s3cret"))
        self.assertEqual(auth.parse_pair("alice:a:b:c"), (b"alice", b"a:b:c"))

    def test_utf8(self):
        self.assertEqual(auth.parse_pair("юзер:пароль"), ("юзер".encode(), "пароль".encode()))

    def test_invalid(self):
        for bad in ("nocolon", ":pass", "user:", "", "u" * 256 + ":p", "u:" + "p" * 256):
            with self.assertRaises(ValueError, msg=bad):
                auth.parse_pair(bad)

    def test_max_length_ok(self):
        user, password = auth.parse_pair("u" * 255 + ":" + "p" * 255)
        self.assertEqual((len(user), len(password)), (255, 255))


class CredentialsTests(unittest.TestCase):
    def setUp(self):
        self.c = Credentials([(b"alice", b"s3cret"), (b"bob", b"hunter2")])

    def test_check(self):
        self.assertTrue(self.c.check(b"alice", b"s3cret"))
        self.assertTrue(self.c.check(bytearray(b"bob"), bytearray(b"hunter2")))
        self.assertFalse(self.c.check(b"alice", b"hunter2"))  
        self.assertFalse(self.c.check(b"alice", b"S3cret"))
        self.assertFalse(self.c.check(b"alice", b""))
        self.assertFalse(self.c.check(b"carol", b"s3cret"))
        self.assertFalse(self.c.check(b"", b""))
        self.assertEqual(len(self.c), 2)

    def test_empty_set_is_error(self):
        with self.assertRaises(ValueError):
            Credentials([])

    def test_password_compared_even_for_unknown_user(self):
        with mock.patch("auth.hmac.compare_digest", wraps=hmac.compare_digest) as m:
            self.assertFalse(self.c.check(b"nobody", b"whatever"))
        m.assert_called_once()


class LoadFileTests(unittest.TestCase):
    def write(self, text):
        fd, path = tempfile.mkstemp()
        self.addCleanup(os.unlink, path)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return path

    def test_comments_blank_lines_and_crlf(self):
        path = self.write("# пользователи\r\nalice:s3cret\r\n\r\n   \r\n  # ещё\r\nbob:p:w\r\n")
        self.assertEqual(auth.load_file(path), [(b"alice", b"s3cret"), (b"bob", b"p:w")])

    def test_error_reports_line_number(self):
        path = self.write("alice:ok\nbroken line\n")
        with self.assertRaises(ValueError) as cm:
            auth.load_file(path)
        self.assertIn(":2:", str(cm.exception))

    def test_missing_file(self):
        with self.assertRaises(OSError):
            auth.load_file("/nonexistent/creds.txt")


if __name__ == "__main__":
    unittest.main()
