"""Offline regression tests of the public Python skill entry points.

Uses only the committed fixtures, a temporary workspace and Python's standard
library. Do not call the Xiumi backend or use the user's real credentials.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(os.environ.get("XIUMI_SKILL_TEST_ROOT", Path(__file__).resolve().parents[1]))
SKILL = ROOT / "skills" / "xiumi-wechat-article"
ASSETS = SKILL / "assets"
SCRIPTS = SKILL / "scripts"


class SkillSmoke(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="xiumi-skill-test-")
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.env = os.environ.copy()
        self.env.update(
            PYTHONUTF8="1",
            PYTHONIOENCODING="utf-8",
            PYTHONDONTWRITEBYTECODE="1",
            XIUMI_CONFIG=str(self.temp / "not-a-real-config.json"),
        )

    def run_script(self, script, *args, expect=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / script), *map(str, args)],
            cwd=self.temp,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(result.returncode, expect, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def generate(self, name="sample-article", *options):
        source = ASSETS / (name + ".md")
        out = self.temp / (name + ".html")
        self.run_script("build_wechat.py", source, "-o", out, *options)
        html = out.read_text(encoding="utf-8")
        self.assertTrue(html.startswith("<section"))
        self.assertNotRegex(html.lower(), r"<(?:style|script)\b|\bclass=|\bid=")
        return source, out, html

    def check(self, source, out, *, expect=0):
        report = self.temp / "report.md"
        log = self.run_script("check_article.py", source, "--html", out,
                              "-o", report, expect=expect)
        text = report.read_text(encoding="utf-8")
        self.assertIn("# 推文质检报告", text)
        self.assertRegex(log, r"\[summary\] errors=\d+ warnings=\d+ chars=\d+")
        return log, text

    def test_department_layout_and_paste_image_placeholder(self):
        source, out, html = self.generate("sample-article", "--placeholder-images")
        match = re.search(r'<p style="margin:0 0 8px;([^"]*)"', html)
        self.assertIsNotNone(match, "missing a normal body paragraph")
        for prop in ("font-size:16px", "color:#000000", "line-height:1.8",
                     "letter-spacing:1px", "text-align:justify", "text-indent:2em"):
            self.assertIn(prop, match.group(1))
        self.assertIn("padding:0 15px", html)
        self.assertIn("同一段文字的三版参数对照", html)
        self.assertNotIn("<img", html)
        log, _ = self.check(source, out)
        self.assertIn("errors=0 warnings=0", log)

    def test_relative_preview_image(self):
        source, out, html = self.generate("sample-article", "--keep-relative")
        self.assertIn('src="images/sample-body-169.jpg"', html)
        self.assertIn('alt="同一段文字的三版参数对照"', html)
        log, _ = self.check(source, out)
        self.assertIn("errors=0 warnings=0", log)

    def test_rich_text_and_escape(self):
        source, out, html = self.generate("sample-richtext", "--placeholder-images")
        for token in ("<strong", "<em", "<table", "<pre", "<code",
                      "a * b * c", "a | b", "&lt;div&gt;", "&amp;",
                      "https://mp.weixin.qq.com", "text-decoration:line-through"):
            self.assertIn(token, html)
        self.assertNotIn("<div> 和", html)
        log, _ = self.check(source, out)
        self.assertIn("errors=0 warnings=0", log)

    def test_bad_typography_is_reported(self):
        _, out, html = self.generate("sample-article", "--placeholder-images")
        # Keep a normal 8px-spacing paragraph so checker examines its style.
        broken = html.replace("font-size:16px", "font-size:15px")
        broken = broken.replace("line-height:1.8", "line-height:1.5")
        broken = broken.replace("letter-spacing:1px", "letter-spacing:2px")
        out.write_text(broken, encoding="utf-8")
        log, report = self.check(out, out)
        self.assertIn("errors=0", log)
        for warning in ("正文不是 16 号字", "行距不是 1.8", "字间距不是 1"):
            self.assertIn(warning, report)

    def test_invalid_html_and_missing_title_fail(self):
        _, out, html = self.generate("sample-article", "--placeholder-images")
        out.write_text(html + '\n<script>alert(1)</script>\n<style>p{color:red}</style>\n',
                       encoding="utf-8")
        log, report = self.check(out, out, expect=1)
        self.assertIn("HTML 含 <script>", report)
        self.assertIn("HTML 含 <style> 标签", report)
        self.assertNotIn("errors=0", log)
        missing = self.temp / "missing-title.md"
        missing.write_text("仅正文，没有标题。\n", encoding="utf-8")
        result = self.run_script("check_article.py", missing, expect=1)
        self.assertIn("frontmatter 缺少 title", result)

    def test_xiumi_cli_compression_vectors(self):
        output = self.run_script("xiumi_cli.py", "selftest")
        match = re.search(r"压缩自检：(\d+)/(\d+) 通过", output)
        self.assertIsNotNone(match, output)
        self.assertEqual(match.group(1), match.group(2))
        self.assertGreaterEqual(int(match.group(1)), 9)
        self.assertFalse(Path(self.env["XIUMI_CONFIG"]).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
