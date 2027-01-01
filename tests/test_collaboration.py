"""Rehearse handoffs, personal memory and governance without using any real project."""

from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import team  # noqa: E402
import scenario  # noqa: E402


class Collaboration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "示例"
        self.root.mkdir()
        self.folder = self.root / ".ai-team"
        self.file = self.folder / "tasks/T.yaml"
        self.call("init", "--config", str(ROOT / "assets/wms-multi.yaml"))

    def call(self, *args, fail=None):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            if fail:
                with self.assertRaises(SystemExit) as ctx:
                    team.cli(["--root", str(self.root), *args])
                self.assertEqual(ctx.exception.code, 1)
                self.assertIn(fail, out.getvalue())
            else:
                team.cli(["--root", str(self.root), *args])
        return out.getvalue()

    def make(
        self, *args, key="T", ver="v1", flow="delivery", role="backend", fail=None
    ):
        self.call(
            "create",
            key,
            "--title",
            "演练",
            "--iteration",
            "S1",
            "--role",
            role,
            "--repo",
            "backend",
            "--flow",
            flow,
            "--requirement",
            "REQ@" + ver,
            *args,
            fail=fail,
        )

    def start(self, who="li"):
        self.call("record", "T", "start", "--by", who)

    def event(self, step, who, *args, ref="r1", fail=None):
        approval = [] if step in ("submit", "withdraw") else ["--result", "pass"]
        self.call(
            "record",
            "T",
            step,
            "--by",
            who,
            "--ref",
            ref,
            "--evidence",
            "模拟",
            *approval,
            *args,
            fail=fail,
        )

    def test_gate_corruption_and_legacy_read(self):
        self.make()
        t = team.load(self.file)
        del t["gates"]["verify"]
        team.write(self.file, t)
        self.call("check", fail="基线")
        self.call("record", "T", "start", "--by", "li", fail="基线")
        for k in ["baseline", "plan", "handoffs"]:
            del t[k]
        team.write(self.file, t)
        self.assertIn("旧任务", self.call("check"))
        self.start()

    def git(self, *args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Example",
                "-c",
                "user.email=example@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "-c",
                f"core.hooksPath={self.base / 'hooks'}",
                *args,
            ],
            cwd=self.root,
            check=True,
            capture_output=True,
        )

    @unittest.skipUnless(shutil.which("git"), "git required")
    def test_git_base_checks_existing_events_and_deletions(self):
        self.make()
        self.start()
        self.git("init")
        self.git("add", ".ai-team")
        self.git("commit", "-m", "local demo")
        self.event("submit", "li")
        self.assertIn("核对 1 个", self.call("check", "--base", "HEAD"))
        t = team.load(self.file)
        t["history"][0]["at"] = "2020-01-01T00:00:00+00:00"
        team.write(self.file, t)
        self.call("check", "--base", "HEAD", fail="改写")
        self.file.unlink()
        self.call("check", "--base", "HEAD", fail="删除")

    def test_transfer_exposes_both_parties(self):
        self.make()
        self.start()
        p = self.folder / "project.yaml"
        cfg = team.load(p)
        cfg["roles"]["backend"]["owner"] = "wang"
        team.write(p, cfg)
        for who in ["li", "wang"]:
            self.assertIn("待接手", self.call("board", "--member", who))
        self.event("submit", "wang", fail="接手")
        self.call("receive", "T", "--by", "li", "--evidence", "模拟", fail="新负责人")
        self.call("receive", "T", "--by", "wang", "--evidence", "交接表")
        self.assertIn("0 项", self.call("board", "--member", "li"))
        self.event("submit", "wang")
        out = self.call("show", "T")
        for s in ("接手记录", "已开始", "已提交", "交接表"):
            self.assertIn(s, out)

    def test_explicit_cross_version_reuse(self):
        self.make()
        self.start()
        for s, m in [
            ("submit", "li"),
            ("review", "sun"),
            ("verify", "zhao"),
            ("accept", "zhang"),
        ]:
            self.event(s, m)
        self.make("--depends", "T", key="L", ver="v2")
        args = ["record", "L", "start", "--by", "li"]
        self.call(*args, fail="跨版本")
        self.call(*args, "--reuse", "兼容矩阵 R2")
        self.assertIn("兼容矩阵 R2", self.call("show", "L"))

    def test_report_scope_and_blocker(self):
        self.make("--scope", "backend:src/App", "--due", "2020-01-01")
        self.make("--scope", "backend:src/app/index.ts", key="B")
        self.make("--depends", "T", key="C")
        self.start()
        for period in ("week", "day", "all"):
            report = self.call("report", "--period", period, "--iteration", "S1")
            for t in ("阻塞 1 项", "修改范围重叠", "已过截止日", "li 已开始", "等待 1"):
                self.assertIn(t, report)
        self.assertIn("任务 0 项", self.call("report", "--iteration", "absent"))
        self.make("--scope", "backend:../file", key="E", fail="相对路径")

    def test_joint_manifest_and_recheck(self):
        self.make("--joint", "--repo", "web", flow="release", role="ops")
        self.start("qian")
        parts = ["--part", "backend=105", "--part", "web=209"]
        self.event("submit", "qian", fail="清单")
        self.event("submit", "qian", *parts[:2], fail="覆盖")
        self.event("submit", "qian", *parts, *parts, fail="重复")
        self.event("submit", "qian", *parts)
        self.call("ready", "T", *parts, fail="待发布")
        for s, m in [
            ("review", "sun"),
            ("verify", "zhao"),
            ("accept", "zhang"),
            ("authorize", "chen"),
        ]:
            self.event(s, m)
        self.assertIn("清单一致", self.call("ready", "T", *parts))
        changed = parts[:-1] + ["web=210"]
        self.call("ready", "T", *changed, fail="制品变化")
        self.event("deploy", "qian", *changed, fail="制品变化")
        self.event("withdraw", "sun", fail="经办人")
        self.event("withdraw", "qian")
        self.event("submit", "qian", *changed, fail="新版本")
        self.event("submit", "qian", *changed, ref="r2")
        self.event("authorize", "chen", ref="r2", fail="review")
        self.assertIn("已撤回", self.call("show", "T"))

    def test_changed_parts_must_not_reuse_review(self):
        self.make("--joint", flow="release", role="ops")
        self.start("qian")
        self.event("submit", "qian", "--part", "backend=105")
        self.event("review", "sun")
        task = team.load(self.file)
        task["history"][1]["parts"]["backend"] = "106"
        team.write(self.file, task)
        self.call("check", fail="制品清单")

    def test_release_transfer_before_deploy(self):
        self.make("--joint", flow="release", role="ops")
        self.start("qian")
        parts = ["--part", "backend=105"]
        self.event("submit", "qian", *parts)
        for step, who in [
            ("review", "sun"),
            ("verify", "zhao"),
            ("accept", "zhang"),
            ("authorize", "chen"),
        ]:
            self.event(step, who)
        p = self.folder / "project.yaml"
        cfg = team.load(p)
        cfg["roles"]["ops"]["owner"] = "wang"
        team.write(p, cfg)
        self.call("ready", "T", *parts, fail="接手")
        self.event("deploy", "wang", *parts, fail="接手")
        self.call(
            "receive", "T", "--by", "wang", "--evidence", "版本、窗口与权限已核对"
        )
        self.assertIn("清单一致", self.call("ready", "T", *parts))
        self.event("deploy", "wang", *parts)
        self.assertIn("已完成", self.call("show", "T"))

    def test_scenario(self):
        with redirect_stdout(StringIO()) as out:
            scenario.main()
        for s in ["制品变化", "已撤回", "已完成", "演练目录已清理"]:
            self.assertIn(s, out.getvalue())

    def tool(self, tool, *args, data=None, fail=None):
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-X",
                "utf8",
                str(ROOT / "scripts" / (tool + ".py")),
                *map(str, args),
            ],
            input=json.dumps(data),
            capture_output=True,
            encoding="utf8",
        )
        self.assertEqual(p.returncode, 1 if fail else 0, p.stdout + p.stderr)
        if fail:
            self.assertIn(fail, p.stderr)
        return p.stdout

    def plan(self):
        return json.loads((ROOT / "assets/agents.json").read_text(encoding="utf-8-sig"))

    def test_agents_dependencies_skills_and_overlap(self):
        plan = self.plan()
        self.assertIn("可派发", self.tool("workbench", "plan", data=plan))
        plan["agents"]["service"]["status"] = "done"
        self.tool("workbench", "plan", data=plan, fail="回报")
        plan["agents"]["service"]["missing"] = ["java-springboot"]
        plan["agents"]["audit"]["status"] = "running"
        self.tool("workbench", "plan", data=plan, fail="前置")
        plan["agents"]["audit"]["status"] = "planned"
        plan["agents"]["data"]["write"] = ["src/Outbound/subfolder"]
        self.tool("workbench", "plan", data=plan, fail="重叠")
        plan["agents"]["data"]["write"] = [".ai-team/tasks"]
        self.tool("workbench", "plan", data=plan, fail="不得")

    @unittest.skipUnless(shutil.which("git"), "git required")
    def test_checkpoint_branch_and_watched_changes(self):
        self.git("init")
        self.git("add", ".ai-team")
        self.git("commit", "-m", "demo")
        dest = self.base / "private.json"
        watch = self.base / "api.md"
        watch.write_text("1")
        args = ["--file", dest, "--root", self.root, "--watch", watch]
        self.tool("workbench", "save", *args, data=self.plan())
        self.tool("workbench", "save", *args, data=self.plan(), fail="文件名")
        before = dest.read_bytes()
        self.assertIn("基线未变", self.tool("workbench", "resume", *args))
        self.git("checkout", "-b", "v2")
        watch.write_text("2")
        (self.root / "source.txt").write_text("dirty")
        output = self.tool("workbench", "resume", *args)
        for msg in ("需复核", "branch", "watched", "当前有改动 True"):
            self.assertIn(msg, output)
        watch.unlink()
        self.assertIn("无法读取原始材料", self.tool("workbench", "resume", *args))
        self.assertEqual(before, dest.read_bytes())
        self.tool(
            "workbench",
            "save",
            "--file",
            self.root / "x",
            "--root",
            self.root,
            data=self.plan(),
            fail="仓库外",
        )

    def test_capabilities_multiple_and_missing(self):
        (self.root / "package.json").write_text(
            '{"dependencies":{"vue":"3","typescript":"5"}}'
        )
        dirs = []
        for name in ("A", "B"):
            v = self.base / name / "vue-best-practices"
            v.mkdir(parents=True)
            (v / "SKILL.md").write_text("---\nname: vue-best-practices\n---\n" + name)
            dirs += ["--dir", v.parent]
        out = self.tool("capabilities", "--root", self.root, *dirs)
        for s in ("同名多份", "typescript-pro 未找到", "发现文件不代表已加载"):
            self.assertIn(s, out)
