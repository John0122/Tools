"""校验宿主机和前端共用的域名配置，确保主站和外链目标各自取值。"""

import os
from pathlib import Path
import subprocess
import unittest


CONFIG = (Path(__file__).resolve().parents[1] / "frontend"
          / "docker-entrypoint.d" / "site-domains.sh")


class SiteDomainTests(unittest.TestCase):
    def configure(self, main_host="", links_host=""):
        # 与容器一样加载配置，只有两个角色都合法才读出最终值。
        return subprocess.run(
            ["sh", "-ec", '. "$1"\nconfigure_site_domains\n'
             'printf "%s\\n" "$TARGET_WEB_MAIN_HOST" "$TARGET_WEB_LINKS_HOST"',
             "site-domains", str(CONFIG)],
            env={**os.environ, "TARGET_WEB_MAIN_HOST": main_host, "TARGET_WEB_LINKS_HOST": links_host},
            capture_output=True, text=True,
        )

    def test_roles_have_independent_defaults(self):
        for main, links, expected in (
            ("", "", ["www.tools-tw-main.com", "www.tools-tw-links.com"]),
            (" a-b.lab.test\t", "", ["a-b.lab.test", "www.tools-tw-links.com"]),
            ("", " xn--bcher-kva.test ", ["www.tools-tw-main.com", "xn--bcher-kva.test"]),
        ):
            with self.subTest(main=main, links=links):
                result = self.configure(main, links)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), expected)

    def test_each_role_requires_one_dns_name(self):
        for item in (" ", "first.lab.test,second.lab.test", "127.0.0.1", "999.1.1.1", "localhost",
                     "https://second.lab.test", "second.lab.test:38443", "*.lab.test",
                     "second..lab.test", "second.lab.test.", "-second.lab.test",
                     "second-.lab.test", "UPPER.lab.test", "second.lab.test;",
                     "second.lab.test\n", "second.lab.test\r", "second lab.test",
                     "second.lab.test/path", "second.lab.test#fragment",
                     "a" * 64 + ".test", ("a" * 63 + ".") * 4 + "test"):
            for main, links in ((item, ""), ("", item)):
                with self.subTest(main=main, links=links):
                    result = self.configure(main, links)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")

    def test_roles_must_have_distinct_normalized_names(self):
        result = self.configure(" main.lab.test", "main.lab.test\t")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
