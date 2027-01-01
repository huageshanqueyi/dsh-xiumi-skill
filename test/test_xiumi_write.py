"""Synthetic CLI and HTTP regression tests. No account or network is used."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(os.environ.get("XIUMI_SKILL_TEST_ROOT", Path(__file__).resolve().parents[1])) / "skills/xiumi-wechat-article/scripts"))
import xiumi_cli as cli
import xiumi_io as api
from test_xiumi_auth import Response


def article(*texts):
    return {"title": "sample", "desc": "old", "version": "2.0",
            "cubes": [{"type": "text", "text": text} for text in texts]}


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cwd = Path.cwd()
        os.chdir(self.temp.name)
        self.addCleanup(os.chdir, self.cwd)
        self.doc = article("<p>&nbsp; &nbsp; first</p>", "<p>second</p>")
        self.saved_at = "2026-12-31T00:00:00Z"
        self.path = "doc/v1"
        self.account = "SYNTHETIC_UID"
        self.writes = []
        self.meta_reads = 0
        self.mutate_after_meta = None
        self.result = {"code": 2}
        p = patch.object(api, "load_config", side_effect=lambda: {"uid": self.account, "cookie": "fake=TEST_ONLY"})
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(api, "_api_open", side_effect=self.respond)
        p.start()
        self.addCleanup(p.stop)
        self.out = io.StringIO()
        p = contextlib.redirect_stdout(self.out)
        p.__enter__()
        self.addCleanup(p.__exit__, None, None, None)

    def respond(self, req, timeout):
        method = req.get_method()
        if method == "GET" and "/data/editing?" in req.full_url:
            return Response(json.dumps(self.doc))
        if method == "GET":
            self.meta_reads += 1
            if self.meta_reads == self.mutate_after_meta:
                self.saved_at += "-changed"
            return Response(json.dumps({"data": {"show_id": 123, "saved_at": self.saved_at, "show_data_path": self.path}}))
        self.writes.append((method, json.loads(req.data) if req.data else None))
        if isinstance(self.result, BaseException):
            raise self.result
        return Response(json.dumps(self.result))

    def edit_file(self, edits):
        Path("edits.json").write_text(json.dumps(edits), encoding="utf-8")

    def export_text(self):
        cli.cmd_text(["123"])
        self.assertTrue(Path("text-123.md").exists())

    def test_write_business_failure_recovery_is_private_and_unique(self):
        self.export_text()
        self.edit_file({"0": "changed"})
        self.result = {"code": -255, "message": "FAKE_SECRET"}
        for _ in range(2):
            with self.assertRaisesRegex(SystemExit, "未确认成功"):
                cli.cmd_edit(["123", "edits.json"])
        self.assertEqual(len(self.writes), 2)
        files = list(Path.cwd().glob("unsaved-123-*.json"))
        self.assertEqual(len(files), 2)
        for file in files:
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
            recovery = json.loads(file.read_text())
            self.assertEqual(recovery["format"], "xiumi-backup-v1")
            self.assertEqual(recovery["baseline"]["show_id"], 123)
            self.assertIn("changed", recovery["document"]["cubes"][0]["text"])
            self.assertNotIn("SYNTHETIC_UID", file.read_text())
        self.assertNotIn("FAKE_SECRET", self.out.getvalue())
        self.assertNotIn("写入成功", self.out.getvalue())

    def test_unknown_write_status_does_not_claim_success(self):
        for response in ({"code":"error"}, {"code": True}, {"code":-0.5},
                         {"data": {}}, {"code":2,"success":False}, {"code":2,"status":"bad"}):
            self.assertFalse(api.response_valid(response, require_confirmation=True))
        for response in ({"code":2}, {"code":"2"}, {"code":0}, {"success":True}):
            self.assertTrue(api.response_valid(response, require_confirmation=True))

    def test_stale_text_block_index_with_same_metadata_refused(self):
        self.export_text()
        self.doc["cubes"].insert(0, {"type": "text", "text": "<p>inserted</p>"})
        self.edit_file({"0":"changed"})
        with self.assertRaisesRegex(SystemExit, "已变化"):
            cli.cmd_edit(["123","edits.json"])
        self.assertEqual(self.writes, [])

    def test_missing_text_export_refused_even_for_valid_edits(self):
        self.edit_file({"0":"changed"})
        with self.assertRaisesRegex(SystemExit, "缺少有效"):
            cli.cmd_edit(["123","edits.json"])
        self.assertEqual(self.writes, [])
        self.assertEqual(self.meta_reads, 0)

    def test_explicit_baseline_file_and_valid_edit(self):
        cli.cmd_text(["123","review.md"])
        self.edit_file({"1":"replacement"})
        cli.cmd_edit(["--baseline","review.md","123","edits.json"])
        self.assertEqual(self.writes[0][0], "PUT")
        self.assertEqual(self.writes[0][1]["lastSavedAt"], self.saved_at)

    def test_invalid_json_and_duplicate_indices_fail(self):
        self.export_text()
        for text in ('{"0":"a","0":"b"}', '{"01":"a"}', '{"²":"a"}', '{"99":"a"}'):
            Path("edits.json").write_text(text, encoding="utf-8")
            with self.assertRaises(SystemExit):
                cli.cmd_edit(["123","edits.json"])
        self.assertEqual(self.writes, [])

    def test_push_fresh_baseline_and_stale_restore(self):
        cli.cmd_pull(["123","backup.json"])
        cli.cmd_push(["123","backup.json"])
        self.assertEqual(len(self.writes), 1)
        self.saved_at += "-new"
        self.path += "-new"
        with self.assertRaisesRegex(SystemExit,"已变化"):
            cli.cmd_push(["123","backup.json"])
        self.assertEqual(len(self.writes), 1)
        cli.cmd_push(["--force","123","backup.json"])
        self.assertEqual(len(self.writes), 2)
        self.assertEqual(self.writes[1][1]["lastSavedAt"], self.saved_at)

    def test_wrong_target_and_account_forbidden_even_forced(self):
        cli.cmd_pull(["123","backup.json"])
        data = json.loads(Path("backup.json").read_text())
        data["baseline"]["show_id"] = 456
        Path("wrong.json").write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(SystemExit,"编号"):
            cli.cmd_push(["123","wrong.json","--force"])
        self.account = "OTHER_SYNTHETIC_UID"
        with self.assertRaisesRegex(SystemExit,"账号"):
            cli.cmd_push(["123","backup.json","--force"])
        self.assertEqual(self.writes, [])

    def test_legacy_backup_explicit_force_and_late_race(self):
        Path("legacy.json").write_text(json.dumps(self.doc), encoding="utf-8")
        with self.assertRaisesRegex(SystemExit,"没有可信基线"):
            cli.cmd_push(["123","legacy.json"])
        self.assertEqual(self.meta_reads, 0)
        self.mutate_after_meta = 3
        with self.assertRaisesRegex(SystemExit,"最后一次"):
            cli.cmd_push(["123","legacy.json","--force"])
        self.assertEqual(self.writes, [])
        # Once this synthetic race is over, explicit legacy restore is allowed.
        self.mutate_after_meta = None
        cli.cmd_push(["--force","123","legacy.json"])
        self.assertEqual(len(self.writes), 1)

    def test_transport_failure_recovers_without_retry_or_secret(self):
        self.export_text()
        self.edit_file({"0":"new"})
        self.result = TimeoutError("SYNTHETIC_SECRET")
        with self.assertRaises(SystemExit) as error:
            cli.cmd_edit(["123","edits.json"])
        self.assertNotIn("SYNTHETIC_SECRET", str(error.exception))
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(len(list(Path.cwd().glob("unsaved-123-*.json"))), 1)

    def test_forged_new_envelope_never_becomes_legacy(self):
        Path("bad.json").write_text(json.dumps({"format":"xiumi-backup-v1","baseline":None,"document":self.doc}), encoding="utf-8")
        with self.assertRaisesRegex(SystemExit,"缺少基线"):
            cli.cmd_push(["123","bad.json","--force"])
        self.assertEqual(self.writes, [])

    def test_rich_noop_is_exact_and_complex_change_rejected(self):
        rich = '<p style="text-align:center"><strong>bold</strong> <a href="https://example.invalid">link</a><img src="abc.png"></p>'
        self.assertEqual(api.replace_plain_block(rich, api.html_to_plain(rich)), rich)
        with self.assertRaisesRegex(SystemExit,"富文本"):
            api.replace_plain_block(rich, "new")
        self.doc["cubes"].append({"type":"text","text":rich})
        self.export_text()
        self.edit_file({"2": api.html_to_plain(rich)})
        cli.cmd_edit(["123","edits.json"])
        self.assertEqual(self.writes, [])
        self.edit_file({"0":"first changed","2":"new"})
        with self.assertRaisesRegex(SystemExit,"富文本"):
            cli.cmd_edit(["123","edits.json"])
        self.assertEqual(self.writes, [])

    def test_simple_paragraph_indentation_and_escape(self):
        self.assertEqual(api.replace_plain_block("<p>old</p>", "a<b & c"), "<p>a&lt;b &amp; c</p>")
        self.assertEqual(api.replace_plain_block("<p>&nbsp; old</p>", "a\nb\n\nc"),
                         "<p>&nbsp; a<br>b</p><p>&nbsp; c</p>")
        with self.assertRaisesRegex(SystemExit,"缩进"):
            api.replace_plain_block("<p>old</p><p>&nbsp; second</p>", "new")
        self.assertEqual(api.html_to_plain("<p>&amp;lt;</p>"), "&lt;")

    def test_metadata_save_failure_also_recovers(self):
        self.result = {"code": -10}
        with self.assertRaises(SystemExit):
            cli.cmd_set_title(["123","new title"])
        files = list(Path.cwd().glob("unsaved-123-*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_text())["document"]["title"], "new title")

    def test_bare_paper_save_rejected_and_metadata_race_detected(self):
        with self.assertRaisesRegex(SystemExit,"缺少当前"):
            api.Paper(123).save(self.doc)
        self.assertEqual(self.writes, [])
        self.mutate_after_meta = 2
        with self.assertRaisesRegex(SystemExit,"读取期间"):
            api.Paper(123).load()

    def test_new_requires_title_and_clears_template_summary(self):
        with patch.object(sys,"argv",["xiumi_cli.py","new","123"]):
            with self.assertRaises(SystemExit) as error:
                cli.main()
            self.assertEqual(error.exception.code, 2)
        with patch.object(sys,"argv",["xiumi_cli.py","new","123","--force"]):
            with self.assertRaises(SystemExit) as error:
                cli.main()
            self.assertEqual(error.exception.code, 2)
        self.assertEqual(self.writes, [])
        self.result = {"code": 2, "data": {"show_id": 456}}
        with patch.object(api,"wrap_data", wraps=api.wrap_data) as wrap:
            cli.cmd_new(["123","title"])
            self.assertEqual(wrap.call_args.args[0]["desc"], "")
        self.assertEqual(self.writes[-1][0],"POST")

    def test_delete_refuses_business_failure(self):
        self.result = {"code": -10}
        with self.assertRaisesRegex(SystemExit,"删除未确认"):
            cli.cmd_delete(["123"])
        self.assertEqual(self.writes[-1][0],"DELETE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
