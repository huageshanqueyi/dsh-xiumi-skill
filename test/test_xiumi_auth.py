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

sys.path.insert(0, str(Path(os.environ.get("XIUMI_SKILL_TEST_ROOT", Path(__file__).resolve().parents[1])) / "skills/xiumi-wechat-article/scripts"))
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

    def test_windows_new_file_is_sealed(self):
        if os.name != "nt":
            self.skipTest("Windows DPAPI only")
        api.save_config(**self.cfg)
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn("FAKE_TEST_SECRET", raw)
        self.assertNotIn("dummy", raw)
        self.assertEqual(json.loads(raw)["format"], api._DPAPI_FORMAT)
        self.assertEqual(api.load_config(), self.cfg)
        self.assertEqual(api.migrate_config(), (self.path, self.path, False))

    def test_legacy_plaintext_migration_preserves_login(self):
        self.path.write_text(json.dumps(self.cfg), encoding="utf-8")
        self.assertEqual(api.load_config(), self.cfg)
        with patch.object(api, "request", side_effect=AssertionError("no network")), contextlib.redirect_stdout(io.StringIO()) as out:
            cli.cmd_auth_migrate([])
        self.assertNotIn("FAKE_TEST_SECRET", out.getvalue())
        self.assertEqual(api.load_config(), self.cfg)
        if os.name == "nt":
            self.assertNotIn("FAKE_TEST_SECRET", self.path.read_text(encoding="utf-8"))

    def test_legacy_location_copy_keeps_source(self):
        legacy = self.path.with_name("legacy.json")
        legacy.write_text(json.dumps(self.cfg), encoding="utf-8")
        with patch.object(api, "config_path", return_value=legacy):
            self.assertEqual(api.migrate_config(), (legacy, self.path, True))
            self.assertEqual(json.loads(legacy.read_text(encoding="utf-8")), self.cfg)
            with self.assertRaises(SystemExit):
                api.migrate_config()
        self.assertEqual(api.load_config(), self.cfg)

    def test_failed_atomic_write_preserves_file(self):
        api.save_config(**self.cfg)
        before = self.path.read_bytes()
        with patch.object(api.os, "replace", side_effect=OSError("FAKE_TEST_SECRET")):
            with self.assertRaises(SystemExit) as e:
                api.save_config("new=value", "newuid")
        self.assertNotIn("FAKE_TEST_SECRET", str(e.exception))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob(".xiumi-*")), [])

    def test_windows_dpapi_failure_preserves_legacy_file(self):
        if os.name != "nt":
            self.skipTest("Windows DPAPI only")
        self.path.write_text(json.dumps(self.cfg), encoding="utf-8")
        before = self.path.read_bytes()
        with patch.object(api, "_windows_dpapi", side_effect=OSError("FAKE_TEST_SECRET")):
            with self.assertRaises(SystemExit) as e:
                api.migrate_config()
        self.assertNotIn("FAKE_TEST_SECRET", str(e.exception))
        self.assertEqual(self.path.read_bytes(), before)

    def test_malformed_dpapi_not_treated_as_another_account(self):
        self.path.write_text(json.dumps({"format": api._DPAPI_FORMAT, "blob": "FAKE_TEST_SECRET!"}), encoding="utf-8")
        before = self.path.read_bytes()
        with self.assertRaises(SystemExit) as e:
            api.load_config()
        self.assertNotIn("FAKE_TEST_SECRET", str(e.exception))
        self.assertEqual(self.path.read_bytes(), before)

    def test_hardlink_and_symlink_rejected_without_changing_target(self):
        target = self.path.with_name("target.json")
        target.write_text(json.dumps(self.cfg), encoding="utf-8")
        before = target.read_bytes()
        try:
            os.link(target, self.path)
        except OSError:
            self.skipTest("filesystem has no hardlink support")
        for operation in (api.load_config, lambda: api.save_config("new=value", "uid")):
            with self.assertRaises(SystemExit):
                operation()
        self.assertEqual(target.read_bytes(), before)
        self.path.unlink()
        try:
            self.path.symlink_to(target)
        except OSError:
            return  # Windows developer-mode symlink permission may be unavailable
        for operation in (api.load_config, lambda: api.save_config("new=value", "uid")):
            with self.assertRaises(SystemExit):
                operation()
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(target.read_bytes(), before)

    def test_unsafe_posix_parent_refused(self):
        if os.name == "nt":
            self.skipTest("POSIX permissions only")
        self.path.write_text(json.dumps(self.cfg), encoding="utf-8")
        self.path.parent.chmod(0o777)
        try:
            with self.assertRaises(SystemExit):
                api.load_config()
            with self.assertRaises(SystemExit):
                api.save_config("new=value", "uid")
        finally:
            self.path.parent.chmod(0o700)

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

    def test_auth_rejects_unknown_business_status(self):
        for body in ('{"code":"Failed","data":[]}', '{"code":true,"data":[]}', '{"code":-0.1,"data":[]}',
                     '{"success":false,"data":[]}', '{"data":[{"title":"missing-id"}]}'):
            with patch.object(api, "_api_open", return_value=Response(body)):
                with self.assertRaisesRegex(SystemExit, "无法验证登录状态"):
                    cli._check_auth(self.cfg)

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
