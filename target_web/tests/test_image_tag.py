"""校验源码构建、启动和打包共用的镜像标签选择规则。"""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


BUILD_SCRIPT = Path(__file__).resolve().parents[1] / "build.sh"


class ImageTagTests(unittest.TestCase):
    def resolve(self, version, env_tag="", cli_tag=None):
        # 仓库副本与命令工作目录分开，验证构建入口总是读取脚本旁的 VERSION。
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "target_web"
            project.mkdir()
            script = project / "build.sh"
            shutil.copyfile(BUILD_SCRIPT, script)
            if version is not None:
                (project / "VERSION").write_text(version, encoding="utf-8")
            args = ["bash", str(script), "--print-tag"]
            if cli_tag is not None:
                args.extend(["--version", cli_tag])
            return subprocess.run(args, cwd=directory, capture_output=True, text=True,
                                  env={**os.environ, "TARGET_WEB_IMAGE_TAG": env_tag})

    def test_file_provides_default_release(self):
        result = self.resolve("12.0.34\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["12.0.34"])

    def test_explicit_tags_override_file(self):
        for version, env_tag, cli_tag, expected in (
            ("1.2.0", "dev-demo", None, "dev-demo"),
            ("1.2.0", "dev-demo", "release-test.2", "release-test.2"),
            (None, "local", None, "local"),
        ):
            with self.subTest(env_tag=env_tag, cli_tag=cli_tag):
                result = self.resolve(version, env_tag, cli_tag)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), [expected])

    def test_missing_or_invalid_release_reports_file(self):
        for version in (None, "", "1.0", "01.0.0", "1.0.0\n2.0.0", "dev-demo"):
            with self.subTest(version=version):
                result = self.resolve(version)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("VERSION", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_invalid_override_reports_tag(self):
        result = self.resolve("1.0.0", env_tag="bad/tag")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("镜像标签格式无效", result.stderr)


if __name__ == "__main__":
    unittest.main()
