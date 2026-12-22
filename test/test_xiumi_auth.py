"""Offline CLI auth tests; no credentials or Xiumi requests."""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/xiumi-wechat-article/scripts"))
import xiumi_io as api
import xiumi_cli as cli


class Response:
    def __init__(self, body):
        self.body = body.encode()
        self.headers = {}
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False
    def read(self):
        return self.body


class TestAuth(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.json"
        env = patch.dict(os.environ, {"XIUMI_CONFIG": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.cfg = {"cookie": "example=FAKE_TEST_SECRET", "uid": "dummy"}

    def test_atomic_local_permissions(self):
        api.save_config(**self.cfg)
        self.assertEqual(api.load_config(), self.cfg)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
            self.path.chmod(0o644)
            api.load_config()
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_bad_config_does_not_leak_body(self):
        self.path.write_text('{"cookie":"FAKE_TEST_SECRET", "uid":')
        with self.assertRaises(SystemExit) as e:
            api.load_config()
        self.assertNotIn("FAKE_TEST_SECRET", str(e.exception))
        self.assertIn("login", str(e.exception))
        with self.assertRaises(SystemExit):
            api.save_config("fake\r\nheader: value", "dummy")

    def test_auth_success_empty_account(self):
        api.save_config(**self.cfg)
        with patch.object(api, "_api_open", return_value=Response('{"data":[]}')) as request, contextlib.redirect_stdout(io.StringIO()) as out:
            cli.cmd_auth_check([])
        self.assertIn("登录状态正常", out.getvalue())
        self.assertEqual(request.call_args.args[0].get_method(), "GET")

    def test_auth_http_error_and_json_error(self):
        for status in (401, 403, 419):
            err = HTTPError("https://xiumi.us/api/x", status, "failure", {}, io.BytesIO(b"FAKE_TEST_SECRET"))
            with patch.object(api, "_api_open", side_effect=err):
                with self.assertRaises(SystemExit) as e:
                    api.request("/api/x", credentials=self.cfg)
            self.assertNotIn("FAKE_TEST_SECRET", str(e.exception))
            self.assertIn("login", str(e.exception))
        for raw in ('{"code":401}', '{"message":"LoginRequired"}', '<html>登录</html>'):
            with patch.object(api, "_api_open", return_value=Response(raw)):
                with self.assertRaisesRegex(SystemExit, "login"):
                    api.request("/api/x", credentials=self.cfg)

    def test_no_api_redirect(self):
        handler = api._NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "", {}, "https://external.invalid/"))
        err = HTTPError("https://xiumi.us/api/x", 302, "", {"Location": "https://external.invalid/"}, io.BytesIO(b""))
        with patch.object(api, "_api_open", side_effect=err):
            with self.assertRaisesRegex(SystemExit, "重定向"):
                api.request("/api/x", credentials=self.cfg)

    def test_failed_login_preserves_old_file(self):
        api.save_config(**self.cfg)
        with patch.object(cli, "getpass", return_value="new=bad"), patch("builtins.input", return_value="dummy"), patch.object(api, "_api_open", return_value=Response('{"code":401}')), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                cli.cmd_login([])
        self.assertEqual(api.load_config(), self.cfg)


if __name__ == "__main__":
    unittest.main()
