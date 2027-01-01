"""Exercise the CLI with disposable project roots, not a live team."""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import team  # noqa: E402


class TeamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "测试 项目"
        self.root.mkdir()
        self.config = self.root / ".ai-team/project.yaml"

    def call(self, *args, error=None, root=None):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            try:
                team.cli(["--root", str(root or self.root), *map(str, args)])
            except SystemExit as e:
                self.assertEqual(e.code, 1, output.getvalue())
                self.assertIsNotNone(error, output.getvalue())
                self.assertIn(error, output.getvalue())
            else:
                self.assertIsNone(error, output.getvalue())
        return output.getvalue()

    def init(self, name="wms-multi", **kw):
        self.call("init", "--config", ROOT / f"assets/{name}.yaml", **kw)

    def task(self, key="T1"):
        return self.config.parent / "tasks" / f"{key}.yaml"

    def make(
        self,
        key="T1",
        role="backend",
        flow="delivery",
        repo="backend",
        req="REQ-017@v2",
        after=None,
        **kw,
    ):
        deps = ["--depends", after] if after else []
        return self.call(
            "create",
            key,
            "--title",
            "确认扣减",
            "--iteration",
            "S1",
            "--role",
            role,
            "--flow",
            flow,
            "--repo",
            repo,
            "--requirement",
            req,
            *deps,
            **kw,
        )

    def act(self, action, who, ref="build-102", result="pass", key="T1", **kw):
        args = ["record", key, action, "--by", who]
        if action != "start":
            args += ["--ref", ref, "--evidence", "模拟 evidence-1"]
            if action != "submit":
                args += ["--result", result]
        return self.call(*args, **kw)

    def change(self, path, update):
        data = team.load(path)
        update(data)
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def test_mono_and_no_overwrite(self):
        self.init("mono")
        before = self.config.read_bytes()
        self.init(error=".ai-team")
        self.assertEqual(self.config.read_bytes(), before)
        self.make(role="dev", flow="fix", repo="app")
        self.make(error="已存在")
        self.act("start", "lin")
        self.act("submit", "lin")
        self.act("verify", "wu")
        self.assertIn("已完成", self.act("accept", "he"))
        self.assertIn("0 项", self.call("board", "--member", "he"))

    def test_dependency_graph_and_invalid_ids(self):
        self.init()
        self.make()
        self.make("WEB", role="web", repo="web", req="NEW@v1", after="T1")
        self.make("MOBILE", repo="mobile", req="OTHER@v1", after="WEB")
        self.act("start", "wang", key="WEB", error="前置任务")
        self.assertIn("等待 T1", self.call("board", "--member", "wang"))
        impact = self.call("impact", "REQ-017")
        self.assertIn("MOBILE", impact)
        self.assertIn("backend, mobile, web", impact)
        self.make("t1", error="大小写冲突")
        self.make("../escape", error="非法 ID")
        self.make("T4", after="DNE", error="找不到依赖")
        self.make("T4", repo="missing", error="未知仓库")
        self.make("T4", req="REQ", error="编号@版本")
        self.change(self.task(), lambda d: d.update(depends=["MOBILE"]))
        self.call("check", error="循环依赖")

    def test_downstream_sees_accepted_artifact(self):
        self.init()
        self.make(role="architect", flow="contract", repo="team")
        self.make("DEV", after="T1")
        self.act("start", "li")
        self.call(
            "record",
            "T1",
            "submit",
            "--by",
            "li",
            "--ref",
            "api-v2-r2",
            "--evidence",
            "contracts/API-17.md",
        )
        self.assertIn("contracts/API-17.md", self.call("board", "--member", "sun"))
        self.act("review", "sun", "api-v2-r2")
        self.act("accept", "zhang", "api-v2-r2")
        self.act("start", "li", key="DEV")
        board = self.call("board", "--member", "li")
        self.assertIn("李四 (li)", board)
        self.assertIn("上游 T1 / api-v2-r2 / contracts/API-17.md", board)
        self.assertNotIn("等待 T1", board)

    def test_release_return_and_stale_signoff(self):
        self.init()
        self.make(flow="release")
        self.act("start", "li")
        self.act("submit", "li")
        self.act("accept", "zhang", error="review")
        self.act("review", "li", error="sun")
        self.act("review", "sun")
        self.act("verify", "zhao", result="return")
        self.assertIn("退回依据", self.call("board", "--member", "li"))
        self.act("submit", "li", error="新版本")
        self.act("submit", "li", "build-103")
        self.act("verify", "zhao", "build-103", error="review")
        self.act("review", "sun", error="版本不符")
        for action, who in [
            ("review", "sun"),
            ("verify", "zhao"),
            ("accept", "zhang"),
            ("authorize", "chen"),
        ]:
            self.act(action, who, "build-103")
        self.act("deploy", "qian", error="版本不符")
        self.assertIn("已完成", self.act("deploy", "qian", "build-103"))
        self.act("submit", "li", "build-104", error="done")
        self.assertEqual(len(team.load(self.task())["history"]), 10)
        self.call("check")

    def test_one_human_multiple_roles_and_handover(self):
        self.init()
        self.change(self.config, lambda p: p["flows"].update(design=dict(review="architect")))
        self.make(flow="design", error="独立性冲突")
        self.assertFalse(self.task().exists())
        self.make()
        self.act("start", "li")
        self.act("submit", "li")

        def transfer(p):
            p["roles"]["backend"]["owner"] = "wang"
            p["roles"]["reviewer"]["owner"] = "li"

        self.change(self.config, transfer)
        self.call("check", error="独立性冲突")
        self.act("review", "li", error="独立性冲突")
        self.change(self.config, lambda p: p["roles"]["reviewer"].update(owner="sun"))
        self.act("review", "sun", result="return")
        self.act("submit", "li", "b2", error="wang")
        self.act("submit", "wang", "b2",error="接手")
        self.call("receive","T1","--by","wang","--evidence","演练移交清单")
        self.act("submit", "wang", "b2")
        self.assertEqual(
            [h["by"] for h in team.load(self.task())["history"]], ["li", "li", "sun", "wang"]
        )

    def test_missing_evidence_duplicate_keys_and_immutable_gates(self):
        self.init()
        self.make()
        self.change(self.config, lambda d: d["flows"].update(delivery={"verify": "qa"}))
        self.act("start", "li")
        before = self.task().read_bytes()
        self.call("record", "T1", "submit", "--by", "li", "--ref", "v1", error="evidence")
        self.assertEqual(before, self.task().read_bytes())
        self.act("submit", "li")
        self.act("verify", "zhao", error="review")
        with self.config.open("a", encoding="utf-8") as f:
            f.write("mode: mono\n")
        self.call("check", error="重复键")

    def test_no_fake_historical_member_and_role_retirement(self):
        self.init()
        self.make()
        self.act("start", "li")
        self.act("submit", "li")
        self.act("review", "sun")
        self.act("verify", "zhao")
        self.act("accept", "zhang")
        self.change(self.config, lambda p: p["roles"].pop("backend"))
        self.call("check")
        self.change(self.task(), lambda d: d["history"][-1].update(by="missing"))
        self.call("check", error="不在名册")

    def test_config_validation_before_writing(self):
        cfg = self.base / "invalid.yaml"
        shutil.copyfile(ROOT / "assets/mono.yaml", cfg)
        self.change(cfg, lambda d: d["repositories"].update(app="../escape"))
        self.call("init", "--config", cfg, error="相对目录")
        self.assertFalse(self.config.parent.exists())
        self.change(cfg, lambda d: d["repositories"].update(app="."))
        self.change(cfg, lambda d: d["roles"]["dev"].update(owner=["lin", "wu"]))
        self.call("init", "--config", cfg, error="ID")
        self.assertFalse(self.config.parent.exists())

    def test_invalid_history_and_release_config(self):
        self.init()
        self.make()
        self.act("start", "li")
        self.act("submit", "li")
        self.act("review", "sun")
        self.change(self.task(), lambda d: d["history"][-1].update(by="li"))
        self.call("check", error="自审")
        self.change(self.config, lambda d: d["flows"].update(prod=dict(deploy="ops")))
        self.call("check", error="授权")

    def test_ops_prepare_and_deploy_five_person_release(self):
        self.init()
        self.make("REL-1", role="ops", flow="release", repo="deploy")
        self.act("start", "qian", key="REL-1")
        self.act("submit", "qian", "rel-v1", key="REL-1")
        self.act("review", "qian", "rel-v1", key="REL-1", error="sun")
        for action, who in [
            ("review", "sun"),
            ("verify", "zhao"),
            ("accept", "zhang"),
            ("authorize", "chen"),
        ]:
            self.act(action, who, "rel-v1", key="REL-1")
        self.assertIn("已完成", self.act("deploy", "qian", "rel-v1", key="REL-1"))
        self.call("check")

    def test_cancel_show_and_member_board_grouping(self):
        self.init()
        self.make("API-1", role="architect", flow="contract", repo="team")
        self.make("DEV-1", role="backend", flow="delivery", repo="backend", after="API-1")
        board_li = self.call("board", "--member", "li")
        self.assertIn("[待我处理]", board_li)
        self.assertIn("[我跟进中 / 等待上游或他人]", board_li)
        self.act("start", "li", key="API-1")
        self.act("submit", "li", "api-v1", key="API-1")
        shown = self.call("show", "API-1")
        self.assertIn("历史记录", shown)
        self.assertIn("api-v1", shown)
        self.call("record", "API-1", "cancel", "--by", "wang", "--evidence", "无权取消", error="取消任务应由")
        self.call("record", "API-1", "cancel", "--by", "li", "--evidence", "需求合并至新版本")
        self.assertIn("已取消", self.call("show", "API-1"))
        self.act("start", "li", key="DEV-1", error="前置任务")
        self.assertIn("API-1（已取消）", self.call("board"))
        self.assertIn("依赖已取消任务 API-1", self.call("check"))
        self.call("record", "DEV-1", "cancel", "--by", "li", "--evidence", "上游已取消")
        self.assertIn("0 项", self.call("board", "--member", "li"))

    def test_role_skills_validation_and_display(self):
        self.init()
        self.make("DEV-1", role="backend", flow="delivery", repo="backend")
        board_li = self.call("board", "--member", "li")
        self.assertIn("java-springboot, mysql", board_li)
        self.assertIn("建议 Skill：java-springboot, mysql", board_li)
        shown = self.call("show", "DEV-1")
        self.assertIn("岗位 Skill：java-springboot, mysql", shown)
        self.act("start", "li", key="DEV-1")
        self.act("submit", "li", "b-1", key="DEV-1")
        board_sun = self.call("board", "--member", "sun")
        self.assertIn("建议 Skill：code-review-and-quality, differential-review", board_sun)
        # Backward compatibility: omitting skills remains valid
        self.change(self.config, lambda p: p["roles"]["backend"].pop("skills", None))
        self.call("check")
        # Invalid skills: empty list, duplicate, non-list, bad name
        self.change(self.config, lambda p: p["roles"]["backend"].update(skills=[]))
        self.call("check", error="非空列表")
        self.change(self.config, lambda p: p["roles"]["backend"].update(skills=["mysql", "MySQL"]))
        self.call("check", error="重复项")
        self.change(self.config, lambda p: p["roles"]["backend"].update(skills="../evil"))
        self.call("check", error="非空列表")
        self.change(self.config, lambda p: p["roles"]["backend"].update(skills=["../evil"]))
        self.call("check", error="非法 Skill 名称")

    @unittest.skipUnless(shutil.which("git"), "Git required for the offline clone exercise")
    def test_git_clones_exchange_without_local_task_dir(self):
        def git(root, *args):
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Demo",
                    "-c",
                    "user.email=test@example.invalid",
                    "-c",
                    "commit.gpgSign=false",
                    "-c",
                    "core.hooksPath=" + str(self.base / "hooks"),
                    *args,
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )

        self.init()
        git(self.root, "init")
        git(self.root, "add", ".ai-team")
        git(self.root, "commit", "-m", "demo")
        git(self.base, "clone", str(self.root), "second")
        other = self.base / "second"
        self.assertFalse((other / ".ai-team/tasks").exists())
        self.make(root=other)
        self.act("start", "li", root=other)
        self.act("submit", "li", root=other)
        git(other, "add", ".ai-team")
        git(other, "commit", "-m", "handoff")
        git(self.root, "pull", "--ff-only", str(other), "HEAD")
        self.assertIn("build-102", self.call("board", "--member", "sun"))
        self.act("review", "sun")
        self.call("check")


if __name__ == "__main__":
    unittest.main()
