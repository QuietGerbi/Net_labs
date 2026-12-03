import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

import main


def run_main(*argv):
    err = io.StringIO()
    with mock.patch.object(sys, "argv", ["main.py", *argv]), \
            mock.patch.object(main, "Proxy") as proxy_cls, \
            contextlib.redirect_stderr(err):
        proxy_cls.return_value.run.side_effect = KeyboardInterrupt
        code = main.main()
    return code, err.getvalue(), proxy_cls


class MainArgsTests(unittest.TestCase):
    def test_default_has_no_credentials(self):
        code, err, proxy_cls = run_main("1080", "1.1.1.1:53")
        self.assertEqual(code, 0)
        proxy_cls.assert_called_once_with(1080, ("1.1.1.1", 53), None)
        self.assertIn("отключена", err)

    def test_auth_options_build_credentials(self):
        fd, path = tempfile.mkstemp()
        self.addCleanup(os.unlink, path)
        with os.fdopen(fd, "w") as f:
            f.write("bob:hunter2\n")
        code, err, proxy_cls = run_main("1080", "1.1.1.1:53", "--auth", "alice:s3cret", "--auth-file", path)
        self.assertEqual(code, 0)
        creds = proxy_cls.call_args.args[2]
        self.assertEqual(len(creds), 2)
        self.assertTrue(creds.check(b"alice", b"s3cret"))
        self.assertTrue(creds.check(b"bob", b"hunter2"))
        self.assertIn("USERNAME/PASSWORD", err)
        self.assertNotIn("s3cret", err)  

    def test_bad_credentials_are_reported(self):
        for argv in (("--auth", "nocolon"), ("--auth-file", "/nonexistent/x")):
            code, err, proxy_cls = run_main("1080", "1.1.1.1:53", *argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("Ошибка учётных данных", err)
            proxy_cls.assert_not_called()

    def test_bad_port_and_dns(self):
        self.assertEqual(run_main("0", "1.1.1.1:53")[0], 2)
        self.assertEqual(run_main("1080", "not-an-address")[0], 2)

    def test_missing_port_exits_2(self):
        with mock.patch.object(sys, "argv", ["main.py"]), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                main.main()
        self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
