"""Offline pagination tests, with mocked Xiumi responses only."""
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(os.environ.get("XIUMI_SKILL_TEST_ROOT", Path(__file__).resolve().parents[1])) / "skills/xiumi-wechat-article/scripts"))
import xiumi_cli as cli
import xiumi_io as api
from test_xiumi_auth import Response


def item(n):
    return {"show_id": n, "title": f"图文 {n}", "saved_at": "2026-12-29T12:00:00.000Z"}


class TestPagination(unittest.TestCase):
    def run_pages(self, pages, args=(), error=None):
        output = io.StringIO()
        requests = []

        def respond(req, timeout):
            self.assertEqual(req.get_method(), "GET")
            parts = urlsplit(req.full_url)
            self.assertEqual(parts.hostname, "xiumi.us")
            q = parse_qs(parts.query)
            self.assertEqual(q["sort_by"], ["created"])
            page = int(q["page"][0])
            requests.append((page, int(q["limit"][0])))
            return Response(json.dumps(pages[page]))

        # Exercise existing CLI -> request -> HTTP seam without a real account.
        with patch.object(api, "load_config", return_value={"cookie": "example=FAKE", "uid": ""}), patch.object(api, "_api_open", side_effect=respond), contextlib.redirect_stdout(output):
            if error is None:
                cli.cmd_list(list(args))
            else:
                with self.assertRaisesRegex(SystemExit, error):
                    cli.cmd_list(list(args))
        return output.getvalue(), requests

    def test_full_account_over_100(self):
        pages = {0: {"data": [item(n) for n in range(1, 101)]},
                 1: {"data": [item(n) for n in range(101, 131)]},
                 2: {"data": []}}
        output, requests = self.run_pages(pages)
        self.assertEqual(len(output.splitlines()), 130)
        self.assertIn("130  2026-12-29T12:00:00", output)
        self.assertEqual(requests, [(0, 100), (1, 100), (2, 100)])

    def test_short_intermediate_page_is_not_end(self):
        output, requests = self.run_pages({0: {"data": [item(1)]}, 1: {"data": [item(2)]}, 2: {"data": []}})
        self.assertIn("图文 2", output)
        self.assertEqual(len(requests), 3)

    def test_single_page_options(self):
        output, requests = self.run_pages({4: {"data": [item(8)]}}, ["--page", "4", "--page-size", "7"])
        self.assertIn("图文 8", output)
        self.assertEqual(requests, [(4, 7)])

    def test_repeat_or_overlap_fails_without_partial_output(self):
        for repeated in ([item(2)], [item(2), item(3)]):
            output, requests = self.run_pages({0: {"data": [item(1), item(2)]}, 1: {"data": repeated}}, error="重复图文编号")
            self.assertEqual(output, "")
            self.assertEqual(len(requests), 2)

    def test_bound_fails_without_partial_output(self):
        output, requests = self.run_pages({0: {"data": [item(1)]}}, ["--max-pages","1"], error="分页上限")
        self.assertEqual(output, "")
        self.assertEqual(len(requests), 1)

    def test_empty_and_invalid_results_are_distinct(self):
        output, _ = self.run_pages({0: {"data": []}})
        self.assertIn("没有图文", output)
        for invalid in ({"message":"FAKE_TEST_SECRET"}, {"data": [{"title": "FAKE_TEST_SECRET"}]}, {"data": None}, {"code": -5, "data": []}, {"success": False, "data": []}, {"code":"error","data":[]}, {"code":"Failed","data":[]}, {"code":True,"data":[]}, {"code":-0.5,"data":[]}, {"code":299,"data":[]}, {"status":"bad","data":[]}, {"error":"failed","data":[]}):
            output, _ = self.run_pages({0: invalid}, error="未完成查询")
            self.assertEqual(output, "")

    def test_invalid_options_do_not_request(self):
        for args in (["--page", "-1"], ["--page-size", "101"], ["--max-pages", "0"], ["--page", "0", "--max-pages", "1"]):
            with patch.object(cli, "request") as req, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:
                    cli.cmd_list(args)
                self.assertEqual(e.exception.code, 2)
                req.assert_not_called()


if __name__ == "__main__":
    unittest.main()
