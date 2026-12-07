"""校验升级时的地址与巡检轮次优先级。Docker 查询由本地数据替代。"""

import os
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
READ_HOSTS = r'''
set -euo pipefail
docker() {
    case "$1:${!#}" in
        compose:frontend) if [[ -n "$FRONT_SETTINGS" ]]; then echo aa; fi ;;
        compose:backend) if [[ -n "$BACK_SETTINGS" ]]; then echo bb; fi ;;
        container:aa) printf '%s\n' "$FRONT_SETTINGS" ;;
        container:bb) printf '%s\n' "$BACK_SETTINGS" ;;
        *) return 1 ;;
    esac
}
. "$1/scripts/upgrade-hosts.sh"
inherit_upgrade_hosts "$1" "$2"
printf '%s\n' "$TARGET_WEB_HOST" "${TARGET_WEB_MAIN_HOST:-}" "${TARGET_WEB_LINKS_HOST:-}" "${TARGET_WEB_MONITOR_ROUND:-}"
'''


class UpgradeHostTests(unittest.TestCase):
    def resolve(self, frontend="", backend="", host="", **overrides):
        # 清空调用终端的部署设置，使每个场景只有显式传入的值。
        env = {**os.environ, "TARGET_WEB_HOST": "", "TARGET_WEB_MAIN_HOST": "",
               "TARGET_WEB_LINKS_HOST": "", "TARGET_WEB_MONITOR_ROUND": "", "FRONT_SETTINGS": frontend,
               "BACK_SETTINGS": backend, **overrides}
        result = subprocess.run(["bash", "-c", READ_HOSTS, "upgrade", str(ROOT), host],
                                env=env, capture_output=True, text=True, check=True)
        return result.stdout.splitlines()

    def test_cli_host_and_explicit_domain_override_deployed_values(self):
        frontend = ("TARGET_WEB_HOST=192.168.5.20\nTARGET_WEB_MAIN_HOST=old.lab.test\n"
                    "TARGET_WEB_LINKS_HOST=links.lab.test")
        settings = self.resolve(frontend, host="192.168.5.30", TARGET_WEB_HOST="192.168.5.10",
                                TARGET_WEB_MAIN_HOST="new.lab.test")
        self.assertEqual(settings, ["192.168.5.30", "new.lab.test", "links.lab.test", ""])

    def test_backend_supplies_missing_settings(self):
        backend = ("TARGET_WEB_HOST=192.168.5.40\nTARGET_WEB_MAIN_HOST=main.lab.test\n"
                   "TARGET_WEB_LINKS_HOST=links.lab.test")
        for frontend, expected_ip in (("", "192.168.5.40"),
                                      ("TARGET_WEB_HOST=192.168.5.30", "192.168.5.30")):
            with self.subTest(frontend=frontend):
                self.assertEqual(self.resolve(frontend, backend),
                                 [expected_ip, "main.lab.test", "links.lab.test", ""])

    def test_round_is_inherited_from_frontend_with_explicit_hosts(self):
        # 即使地址已给全，升级仍要沿用前端的轮次；显式轮次优先。
        hosts = {"TARGET_WEB_HOST": "192.168.5.30", "TARGET_WEB_MAIN_HOST": "main.lab.test",
                 "TARGET_WEB_LINKS_HOST": "links.lab.test"}
        frontend = "TARGET_WEB_MONITOR_ROUND=2"
        self.assertEqual(self.resolve(frontend, **hosts)[-1], "2")
        self.assertEqual(self.resolve(frontend, TARGET_WEB_MONITOR_ROUND="1", **hosts)[-1], "1")

    def test_empty_project_leaves_addresses_for_startup_defaults(self):
        self.assertEqual(self.resolve(), ["", "", "", ""])
