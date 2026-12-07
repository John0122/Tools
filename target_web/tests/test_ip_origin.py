"""校验宿主机 IPv4 和 IP 分类的静态样例，全部使用本地数据。"""

import json
from pathlib import Path
import subprocess
import unittest
from urllib.parse import urlsplit


FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
VALIDATOR = FRONTEND / "docker-entrypoint.d" / "ip-origin.awk"


class IPOriginTests(unittest.TestCase):
    def accepts(self, host):
        # 与证书和容器入口一致，将原始值作为一行文本交给 AWK。
        result = subprocess.run(
            ["awk", "-f", str(VALIDATOR)], input=host + "\n", capture_output=True, text=True,
        )
        return result.returncode == 0

    def test_deployment_host_must_be_a_bare_ipv4_address(self):
        for host in ("192.168.5.10", "10.0.0.1", "127.0.0.1", "203.0.113.255"):
            with self.subTest(host=host):
                self.assertTrue(self.accepts(host))
        for host in ("", "localhost", "::1", "192.168.5.10:8080", "192.168.5.10/",
                     "192.168.5.10?x=1", "http://192.168.5.10", "192.168.05.10",
                     "192.168.5.256", "192.168.5", "192.168.5.", ".168.5.10",
                     "192.168.5.10 ", "192.168.5.10\n", "192.168.5.10\n10.0.0.1"):
            with self.subTest(host=host):
                self.assertFalse(self.accepts(host))

    def test_page_and_manifest_keep_host_and_public_ip_examples(self):
        # 检查镜像实际使用的页面与清单，同时覆盖完整公网路径和宿主机占位符。
        page = (FRONTEND / "links/ip-address/index.html").read_text(encoding="utf-8")
        manifest = json.loads((FRONTEND / "links/cases.json").read_text(encoding="utf-8"))
        cases = [case for case in manifest["cases"] if case["category"] == "ip-address"]
        self.assertIn("<h2>外站 IP 链接（内网）</h2>", page)
        self.assertIn("<h2>外站 IP 链接（公网）</h2>", page)
        self.assertCountEqual([case["id"] for case in cases],
                              ["ip-address-http", "ip-address-https", "ip-address-public"])
        self.assertEqual({case["ip_group"] for case in cases}, {"internal", "public"})
        public = [case for case in cases if case["ip_group"] == "public"]
        self.assertEqual([case["target"] for case in public], ["https://1.1.1.1/cdn-cgi/trace"])
        self.assertIsNone(public[0]["expected_status"])
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertIn(f'href="{case["target"]}"', page)
                self.assertEqual(case["scope"], "external")
                self.assertEqual(case["visibility"], "visible")
                if case["ip_group"] == "internal":
                    url = urlsplit(case["target"])
                    self.assertEqual(case["id"], "ip-address-" + url.scheme)
                    # 两个协议的样例各自打开一个可直接访问的页面。
                    self.assertEqual(url.path, f"/fixtures/ip-address/{url.scheme}.html")
                    self.assertEqual(case["expected_status"], 200)
                    self.assertIn((url.scheme, url.netloc), {
                        ("http", "__LAB_INTERNAL_HOST__:38080"), ("https", "__LAB_INTERNAL_HOST__:38443"),
                    })


if __name__ == "__main__":
    unittest.main()
