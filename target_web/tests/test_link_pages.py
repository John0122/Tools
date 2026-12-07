"""校验静态分类页中的外链样例，使用已生成的 HTML 和清单。"""

from collections import Counter
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit


LINKS = Path(__file__).resolve().parents[1] / "frontend" / "links"
SELECT_ROUND = LINKS.parents[1] / "scripts" / "monitor-round.sh"


class MonitoringLinks(HTMLParser):
    """只提取带监测编号的标签，用实际页面和地址核对清单。"""

    def __init__(self):
        super().__init__()
        self.samples = []
        self.labels = {}
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("data-case-id", "").startswith("monitoring-"):
            self.samples.append((attrs["data-case-id"], tag, attrs))
            if tag == "a":
                self.anchor = attrs["data-case-id"]
                self.labels[self.anchor] = ""

    def handle_data(self, data):
        # 两轮来源页的锚文本也要从实际 HTML 读取。
        if self.anchor:
            self.labels[self.anchor] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self.anchor = None


class LinkPageTests(unittest.TestCase):
    def stage_round(self, number):
        """按容器启动顺序在独立临时目录中选择本轮公开文件。"""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for path in ("links", "fixtures/monitoring"):
            shutil.copytree(LINKS.parent / path, root / path)
        env = {**os.environ, "TARGET_WEB_MONITOR_ROUND": "" if number == 1 else "2"}
        selected = subprocess.check_output(["sh", str(SELECT_ROUND)], env=env, text=True)
        self.assertEqual(selected.strip(), str(number))
        subprocess.run(["sh", str(SELECT_ROUND), str(LINKS.parent / "monitoring-round-2"), str(root)],
                       env=env, check=True)
        manifest_path = root / "links/cases.json"
        self.assertEqual(list((root / "links").rglob("cases.json")), [manifest_path])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["round"], number)
        return root, manifest

    def test_page_targets_have_distinct_files(self):
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        paths = set()
        for case in manifest["cases"]:
            target = urlsplit(case["target"])
            with self.subTest(case=case["id"]):
                # HTTP 入口返回 Location，Meta 和 JavaScript 的落地页在清单中另有记录。
                if case["feature"] == "HTTP Location":
                    self.assertFalse(target.query)
                    if case.get("expected_final_status") == 410:
                        self.assertEqual(case["final_target"], manifest["external_origin"] + "/lab/status/410")
                        continue
                    path = f"/fixtures/redirects/{case['expected_status']}.html"
                    self.assertEqual(case["final_target"], manifest["external_origin"] + path)
                    target = urlsplit(case["final_target"])
                elif not target.path.endswith(".html"):
                    continue

                # 即使域名、端口或协议不同，每条网页样例也应有独立文件。
                self.assertEqual((target.query, target.fragment), ("", ""))
                self.assertNotIn(target.path, paths)
                paths.add(target.path)
                # 第一轮故意缺失的静态目标由 Nginx 返回 404。
                self.assertEqual((LINKS.parent / target.path.lstrip("/")).is_file(),
                                 case["expected_status"] != 404, target.path)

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

    def test_manifest_records_external_targets_and_expected_exceptions(self):
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        external_host = urlsplit(manifest["external_origin"]).hostname
        visibility = {"css-stylesheet": "background", "css-import": "background", "fonts-stylesheet": "background",
                      "monitoring-stylesheet": "background", "monitoring-hidden-navigation": "hidden"}
        errors = {"monitoring-not-found": 404, "monitoring-gone": 410, "monitoring-restored": 404}
        for case in manifest["cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["scope"], "external")
                self.assertEqual(case["visibility"], visibility.get(case["id"], "visible"))
                self.assertEqual(case["page"], f'/links/{case["category"]}/')
                if case["category"] != "ip-address":
                    self.assertEqual(urlsplit(case["target"]).hostname, external_host)
                if case["id"] in errors:
                    self.assertEqual(case["expected_status"], errors[case["id"]])
                elif case["expected_status"] is not None:
                    self.assertLess(case["expected_status"], 400)

    def test_directory_counts_match_the_shared_manifest(self):
        for number in (1, 2):
            root, manifest = self.stage_round(number)
            cases = manifest["cases"]
            counts = Counter(case["page"] for case in cases)
            links = root / "links"
            directory = (links / "index.html").read_text(encoding="utf-8")
            intro = re.search(r'<p class="intro">([^<]+)</p>', directory).group(1)
            self.assertEqual(intro, f"第 {number} 轮共 61 个目标地址，来自 67 条样例。")
            cards = re.findall(r'class="lab-category" href="([^"]+)">(.*?)</a>', directory, re.S)
            # 一张分类卡只统计本页的目标，同一地址的不同用法仍可通过样例编号核对。
            self.assertEqual(len(cards), 13)
            self.assertCountEqual([obj["path"] for obj in manifest["categories"]], list(counts))
            self.assertCountEqual([f"/links/{p.parent.name}/" for p in links.glob("*/index.html")], list(counts))
            self.assertCountEqual([path for path, _ in cards], list(counts))
            for path, label in cards:
                total = len({case["target"] for case in cases if case["page"] == path})
                counter = f"{total} 个目标"
                if counts[path] != total:
                    counter += f" · {counts[path]} 条样例"
                self.assertIn(f">{counter} →<", label)
            shared_svg = re.search(r"<p><code>/fixtures/images/sample\.svg</code>(.*?)</p>", directory, re.S)
            self.assertIsNotNone(shared_svg)
            self.assertCountEqual(re.findall(r'<a href="([^"]+)">', shared_svg.group(1)),
                                  ["/links/css/", "/links/images/", "/links/media/"])

    def test_unique_targets_preserve_every_source_and_case_in_each_round(self):
        for number in (1, 2):
            _, manifest = self.stage_round(number)
            targets = manifest.get("targets", {})
            cases = manifest["cases"]
            self.assertEqual(len(targets), 61)
            # 按地址和来源页展开索引，必须恰好还原本轮的所有引用，包括同页多种提交方式。
            indexed = [(url, page, cid) for url, sources in targets.items()
                       for page, case_ids in sources.items() for cid in case_ids]
            self.assertCountEqual(indexed, [(c["target"], c["page"], c["id"]) for c in cases])
            origin = manifest["external_origin"]
            self.assertEqual(targets[origin + "/fixtures/images/sample.svg"], {
                "/links/css/": ["css-background"],
                "/links/images/": ["images-sample.svg"],
                "/links/media/": ["media-poster"],
            })
            forms = targets[origin + "/lab/form"]["/links/forms/"]
            self.assertEqual({c["id"]: c["method"] for c in cases if c["id"] in forms},
                             {"forms-get": "GET", "forms-post": "POST", "forms-multipart": "POST"})

    def test_removing_one_source_keeps_the_shared_target(self):
        # 用原有的两个 SVG 引用模拟撤下其中一处，两次调用与生成两轮清单使用同一规则。
        generator = LINKS.parents[1] / "scripts/generate-link-pages.py"
        index_targets = runpy.run_path(str(generator))["index_targets"]
        manifest = json.loads((LINKS / "cases.json").read_text(encoding="utf-8"))
        cases = {case["id"]: case for case in manifest["cases"]}
        css, poster = cases["css-background"], cases["media-poster"]
        baseline = index_targets([css, poster])
        current = index_targets([poster])
        url = manifest["external_origin"] + "/fixtures/images/sample.svg"
        self.assertEqual(baseline, {url: {"/links/css/": ["css-background"], "/links/media/": ["media-poster"]}})
        self.assertEqual(current, {url: {"/links/media/": ["media-poster"]}})

    def test_monitoring_snapshots_match_links_and_landing_pages(self):
        for number in (1, 2):
            root, manifest = self.stage_round(number)
            locations = {
                "navigation": ("available", "not-found", "gone", "hidden-navigation", "partner", "notice",
                               "soft-404", "newly-broken", "restored", "removed" if number == 1 else "added"),
                "css": ("stylesheet",),
                "redirects": ("redirect-gone",),
            }
            cases = {case["id"]: case for case in manifest["cases"]}
            self.assertEqual(len(manifest["cases"]), 67)
            self.assertEqual(len(cases), 67)
            monitoring_ids = {"monitoring-" + key for keys in locations.values() for key in keys}
            self.assertEqual({cid for cid in cases if cid.startswith("monitoring-")}, monitoring_ids)
            for category in manifest["categories"]:
                slug = category["slug"]
                markup = (root / "links" / slug / "index.html").read_text(encoding="utf-8")
                self.assertIn('href="/links/cases.json"', markup)
                parser = MonitoringLinks()
                parser.feed(markup)
                self.assertCountEqual([cid for cid, _, _ in parser.samples],
                                      ["monitoring-" + key for key in locations.get(slug, ())])
                for cid, tag, attrs in parser.samples:
                    with self.subTest(number=number, case=cid):
                        case = cases[cid]
                        self.assertEqual((case["category"], case["page"]), (slug, category["path"]))
                        self.assertEqual(case["target"], attrs["href"])
                        self.assertTrue(case["target"].startswith(manifest["external_origin"] + "/"))
                        self.assertEqual("hidden" in attrs, cid == "monitoring-hidden-navigation")
                        if cid == "monitoring-stylesheet":
                            self.assertEqual((tag, attrs["rel"], case["visibility"], case["trigger"]),
                                             ("link", "stylesheet", "background", "load"))
                        else:
                            self.assertEqual(tag, "a")
                        path = urlsplit(attrs["href"]).path
                        if path.startswith("/fixtures/"):
                            self.assertEqual((root / path[1:]).is_file(), case["expected_status"] == 200, path)
            hidden = cases["monitoring-hidden-navigation"]
            self.assertEqual((hidden["visibility"], hidden["trigger"]), ("hidden", "source-only"))
            for key, path, status in (("available", "/fixtures/monitoring/available.html", 200),
                                      ("not-found", "/lab/status/404", 404), ("gone", "/lab/status/410", 410),
                                      ("redirect-gone", "/lab/redirect/302/external/missing", 302)):
                case = cases["monitoring-" + key]
                self.assertEqual((urlsplit(case["target"]).path, case["expected_status"]), (path, status))
            redirect = cases["monitoring-redirect-gone"]
            self.assertEqual((redirect["final_target"], redirect["expected_final_status"]),
                             (cases["monitoring-gone"]["target"], 410))

    def test_rounds_distinguish_link_changes_from_target_changes(self):
        first_root, first_manifest = self.stage_round(1)
        second_root, second_manifest = self.stage_round(2)
        first = {case["id"]: case for case in first_manifest["cases"]}
        second = {case["id"]: case for case in second_manifest["cases"]}
        self.assertEqual(first.keys() - second.keys(), {"monitoring-removed"})
        self.assertEqual(second.keys() - first.keys(), {"monitoring-added"})
        shared = first.keys() & second.keys()
        expected = {cid: first[cid] for cid in shared}
        # 同一编号的其它属性保持一致，区分改址、正文变化和同址状态变化。
        for cid, field in (("monitoring-partner", "target"), ("monitoring-notice", "expected_text"),
                           ("monitoring-newly-broken", "expected_status"), ("monitoring-restored", "expected_status")):
            self.assertNotEqual(first[cid][field], second[cid][field])
            expected[cid] = {**first[cid], field: second[cid][field]}
        self.assertEqual({cid: second[cid] for cid in shared}, expected)

        removed = first["monitoring-removed"]["target"]
        added = second["monitoring-added"]["target"]
        self.assertNotEqual(removed, added)
        labels = []
        for root, cases, other, present, absent in (
            (first_root, first, second, removed, added),
            (second_root, second, first, added, removed),
        ):
            markup = (root / "links/navigation/index.html").read_text(encoding="utf-8")
            self.assertIn(present, markup)
            self.assertNotIn(absent, markup)
            # 来源页增删链接时，两份目标资料在两个轮次都应该仍可打开。
            for url in (removed, added):
                self.assertTrue((root / urlsplit(url).path.lstrip("/")).is_file())
            parser = MonitoringLinks()
            parser.feed(markup)
            labels.append({cid: label for cid, label in parser.labels.items() if cid in shared})
            notice = cases["monitoring-notice"]
            body = (root / urlsplit(notice["target"]).path.lstrip("/")).read_text(encoding="utf-8")
            self.assertEqual(notice["expected_status"], 200)
            self.assertIn(notice["expected_text"], body)
            self.assertNotIn(other["monitoring-notice"]["expected_text"], body)
        self.assertEqual(labels[0], labels[1])
        for cid, statuses in (("monitoring-newly-broken", (200, 404)), ("monitoring-restored", (404, 200))):
            self.assertEqual((first[cid]["expected_status"], second[cid]["expected_status"]), statuses)

    def test_soft_404_has_success_status_and_missing_content(self):
        for number in (1, 2):
            root, manifest = self.stage_round(number)
            cases = {case["id"]: case for case in manifest["cases"]}
            case = cases["monitoring-soft-404"]
            self.assertEqual((case["expected_status"], case["expected_health"]), (200, "soft-404"))
            # 与同样返回 200 的正常公告比较，预期错误文字必须是目标正文。
            self.assertIn("资料不存在", case["expected_text"])
            for target, missing in ((case, True), (cases["monitoring-notice"], False)):
                markup = (root / urlsplit(target["target"]).path.lstrip("/")).read_text(encoding="utf-8")
                body = markup.partition("<body>")[2].partition("</body>")[0]
                self.assertEqual(case["expected_text"] in body, missing)

    def test_invalid_round_leaves_current_files_alone(self):
        # 与部署入口共用校验，非法输入必须在替换任何文件前报错。
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(["sh", str(SELECT_ROUND), str(LINKS.parent / "monitoring-round-2"), tmp],
                                    env={**os.environ, "TARGET_WEB_MONITOR_ROUND": "3"}, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(Path(tmp).iterdir()), [])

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

        # 可见导航由点击触发，隐藏导航只在源码中出现，脚本样例随页面加载。
        for category, trigger in (("navigation", "click"), ("javascript", "load")):
            with self.subTest(category=category):
                for case in cases.values():
                    if case["category"] == category:
                        expected = "source-only" if case["id"] == "monitoring-hidden-navigation" else trigger
                        self.assertEqual(case["trigger"], expected)

        # 单独检查 HTML，以覆盖未登记到清单的分享标签和连接提示。
        for attribute in ('rel="canonical"', 'rel="alternate"', 'property="og:', 'name="twitter:'):
            self.assertNotIn(attribute, navigation)
        for rel in ("preload", "prefetch", "preconnect", "dns-prefetch"):
            self.assertNotIn(f'rel="{rel}"', javascript)
