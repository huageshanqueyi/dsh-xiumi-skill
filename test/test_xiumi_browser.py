"""Browser helper tests: opens no real browser."""
import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(os.environ.get("XIUMI_SKILL_TEST_ROOT", Path(__file__).resolve().parents[1])) / "skills/xiumi-wechat-article/scripts"))
import xiumi_browser as helper


class BrowserPlanTest(unittest.TestCase):
    def test_default_is_local(self):
        for operation in helper.PLANS:
            with patch.object(helper.webbrowser, "open") as opened, contextlib.redirect_stdout(io.StringIO()) as out:
                helper.main([operation])
            opened.assert_not_called()
            self.assertIn("不自动点击", out.getvalue())

    def test_opt_in_opens_only_fixed_homepage(self):
        with patch.object(helper.webbrowser, "open", return_value=True) as opened, contextlib.redirect_stdout(io.StringIO()):
            helper.main(["cover", "--open"])
        opened.assert_called_once_with("https://xiumi.us", new=2)


if __name__ == "__main__":
    unittest.main()
