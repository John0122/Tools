"""校验静态分类页中的外链样例，使用已生成的 HTML 和清单。"""

import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit


LINKS = Path(__file__).resolve().parents[1] / "frontend" / "links"


class LinkPageTests(unittest.TestCase):
    def test_page_targets_have_distinct_files(self):
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        paths = set()
        for case in manifest["cases"]:
            target = urlsplit(case["target"])
            with self.subTest(case=case["id"]):
                # HTTP 入口返回 Location，Meta 和 JavaScript 的落地页在清单中另有记录。
                if case["feature"] == "HTTP Location":
                    self.assertFalse(target.query)
                    path = f"/fixtures/redirects/{case['expected_status']}.html"
                    self.assertEqual(case["final_target"], manifest["external_origin"] + path)
                    target = urlsplit(case["final_target"])
                elif not target.path.endswith(".html"):
                    continue

                # 即使域名、端口或协议不同，每条网页样例也应有独立文件。
                self.assertEqual((target.query, target.fragment), ("", ""))
                self.assertNotIn(target.path, paths)
                paths.add(target.path)
                self.assertTrue((LINKS.parent / target.path.lstrip("/")).is_file(), target.path)

    def test_browser_redirects_use_manifest_destinations(self):
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        cases = {case["id"]: case for case in manifest["cases"]}
        # 分别核对浏览器实际读取的刷新标签和脚本调用。
        for key, markup in (("meta", '<meta http-equiv="refresh" content="1;url={}">'),
                            ("js", 'window.location.replace("{}")')):
            with self.subTest(key=key):
                entry = cases[f"redirects-{key}"]
                target = cases[f"redirects-{key}-target"]["target"]
                self.assertEqual(entry["final_target"], target)
                source = LINKS.parent / urlsplit(entry["target"]).path.lstrip("/")
                self.assertIn(markup.format(target), source.read_text(encoding="utf-8"))

    def test_manifest_records_normal_external_targets(self):
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        external_host = urlsplit(manifest["external_origin"]).hostname
        for case in manifest["cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["scope"], "external")
                self.assertEqual(case["visibility"], "visible")
                if case["category"] != "ip-address":
                    self.assertEqual(urlsplit(case["target"]).hostname, external_host)
                if case["expected_status"] is not None:
                    self.assertLess(case["expected_status"], 400)

    def test_pages_omit_hidden_resources_and_failed_redirects(self):
        # 首跳为 302 的失效链和未登记的 script/link 都可能只从 HTML 中发现。
        for page in LINKS.glob("*/index.html"):
            markup = page.read_text(encoding="utf-8")
            with self.subTest(category=page.parent.name):
                for path in ("/fixtures/hidden/", "/fixtures/missing/", "/lab/status/404",
                             "/lab/status/410", "/external/missing"):
                    self.assertNotIn(path, markup)

    def test_navigation_and_script_pages_use_static_links(self):
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        cases = {case["id"]: case for case in manifest["cases"]}
        navigation = (LINKS / "navigation/index.html").read_text(encoding="utf-8")
        javascript = (LINKS / "javascript/index.html").read_text(encoding="utf-8")

        # 页面和清单都应移除点击后才创建链接或脚本的样例。
        self.assertNotIn("navigation-dynamic", cases)
        self.assertNotIn("data-create-link", navigation)
        self.assertNotIn("javascript-dynamic-script", cases)
        self.assertNotIn("data-load-script", javascript)

        # 导航页的样例由点击触发，脚本页的样例随页面加载。
        for category, trigger in (("navigation", "click"), ("javascript", "load")):
            with self.subTest(category=category):
                triggers = {case["trigger"] for case in cases.values() if case["category"] == category}
                self.assertEqual(triggers, {trigger})

        # 单独检查 HTML，以覆盖未登记到清单的分享标签和连接提示。
        for attribute in ('rel="canonical"', 'rel="alternate"', 'property="og:', 'name="twitter:'):
            self.assertNotIn(attribute, navigation)
        for rel in ("preload", "prefetch", "preconnect", "dns-prefetch"):
            self.assertNotIn(f'rel="{rel}"', javascript)
