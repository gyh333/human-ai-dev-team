"""Exercise the assistant's structured onboarding boundary using disposable projects."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "虚构 协作仓"
        self.root.mkdir()
        self.draft = json.loads(
            (ROOT / "assets/onboarding.json").read_text(encoding="utf-8-sig")
        )

    def call(self, *args, root=None, fail=None, raw=None, site=False, script="onboard"):
        flags = [] if site else ["-S"]
        data = json.dumps(self.draft, ensure_ascii=False) if raw is None else raw
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                *flags,
                str(ROOT / f"scripts/{script}.py"),
                "--root",
                str(root or self.root),
                *args,
            ],
            input=data,
            encoding="utf8",
            capture_output=True,
            check=False,
        )
        result = p.stdout + p.stderr
        self.assertNotIn("Traceback", result)
        self.assertEqual(p.returncode, 1 if fail else 0, result)
        if fail:
            self.assertIn(fail, result)
        return result

    def preview(self):
        result = self.call("preview")
        self.assertEqual(list(self.root.iterdir()), [])
        return re.search(r"预览编号 ([a-f0-9]{16})", result)[1]

    def test_no_dependency_probe_and_preview_are_read_only(self):
        self.assertIn("沿用原工单", self.call("probe", raw=""))
        out = self.call("preview")
        for label in (
            "架构师",
            "后端开发",
            "孙工",
            "独立验证",
            "未写入",
            "api-designer",
        ):
            self.assertIn(label, out)
        self.assertIn("本流程未包含：发布授权、部署结果", out)
        self.assertIn(".ai-team/project.yaml", out)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_preview_bound_to_location_and_plan(self):
        token = self.preview()
        other = self.root.parent / "另一个仓"
        other.mkdir()
        self.call("apply", "--confirm", token, root=other, fail="重新预览")
        self.assertEqual(list(other.iterdir()), [])
        self.draft["flows"]["delivery"]["by"].pop()
        self.call("apply", "--confirm", token, fail="重新预览")
        self.assertEqual(list(self.root.iterdir()), [])
        self.call("apply", "--confirm", self.preview(), fail="PyYAML")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_apply_existing_project_and_descendant(self):
        token = self.preview()
        self.call("apply", "--confirm", token, site=True)
        file = self.root / ".ai-team/project.yaml"
        original = file.read_bytes()
        cfg = yaml.safe_load(original)
        self.assertEqual(cfg["schema"], 1)
        self.assertNotIn("by", cfg["flows"]["delivery"])
        self.assertNotIn("release", cfg["flows"])
        self.assertEqual(cfg["roles"]["architect"]["owner"], "li")
        self.assertEqual(list((file.parent / "tasks").iterdir()), [])
        self.call("check", site=True, script="team")
        board = self.call("board", "--member", "li", site=True, script="team")
        self.assertIn("架构师", board)
        self.assertIn("后端开发", board)
        self.call("apply", "--confirm", token, site=True, fail="已有")
        folder = self.root / "app"
        folder.mkdir()
        self.assertIn(str(file), self.call("probe", root=folder))
        self.call("preview", root=folder, fail="已有")
        self.assertEqual(file.read_bytes(), original)
        self.assertEqual(list(folder.iterdir()), [])
        (folder / ".git").mkdir()
        self.assertIn("未发现", self.call("probe", root=folder))

    def test_new_project_routes_first_real_task_to_its_owner(self):
        self.call("apply", "--confirm", self.preview(), site=True)
        self.call(
            "create",
            "API-17",
            "--title",
            "出库契约",
            "--iteration",
            "S1",
            "--requirement",
            "REQ-017@v2",
            "--role",
            "architect",
            "--repo",
            "team",
            "--flow",
            "contract",
            site=True,
            script="team",
        )
        board = self.call("board", "--member", "li", site=True, script="team")
        self.assertIn("API-17 出库契约", board)
        self.assertIn("待开始 → 系统架构师 / 李四 (li)", board)
        self.call("check", site=True, script="team")

    def test_partial_or_broken_setup_is_preserved(self):
        folder = self.root / ".ai-team"
        folder.mkdir()
        self.call("probe", fail="配置缺失")
        self.call("preview", fail="配置缺失")
        self.assertEqual(list(folder.iterdir()), [])

    def test_duplicate_and_invalid_data(self):
        self.call("preview", raw='{"web":"li","web":"wang"}', fail="重复键")
        self.call("preview", raw="[]", fail="非空映射")
        self.draft["members"]["second"] = "李四"
        self.call("preview", fail="同名成员")
        del self.draft["members"]["second"]
        self.draft["repositories"] = {"app": "one.git"}
        self.call("preview", fail="多仓项目")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_self_review_and_undeclared_role_rejected(self):
        self.draft["roles"]["reviewer"] = "li"
        self.call("preview", fail="独立性冲突")
        self.draft["roles"]["reviewer"] = "wang"
        self.call("preview", fail="web 经办")
        self.draft["roles"]["reviewer"] = "sun"
        self.draft["flows"]["contract"]["by"] = ["unknown"]
        self.call("preview", fail="未登记")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_mono_and_custom_role(self):
        self.draft.update(
            mode="mono",
            repositories={"app": "."},
            roles={
                "client": {
                    "owner": "wang",
                    "name": "客户端",
                    "skills": ["flutter-expert"],
                },
                "qa": "zhao",
            },
            flows={"fix": {"by": ["client"], "verify": "qa"}},
        )
        self.call("apply", "--confirm", self.preview(), site=True)
        self.assertIn(
            "flutter-expert",
            self.call("board", "--member", "wang", site=True, script="team"),
        )

    def test_release_still_needs_independent_authorization(self):
        self.draft["flows"] = {
            "release": dict(
                by=["ops"],
                review="reviewer",
                verify="qa",
                accept="product",
                authorize="architect",
                deploy="ops",
            )
        }
        self.preview()
        self.draft["flows"]["release"]["authorize"] = "ops"
        self.call("preview", fail="多个独立步骤")
        del self.draft["flows"]["release"]["authorize"]
        self.call("preview", fail="授权之后")
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
