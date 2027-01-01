"""Disposable multi-person rehearsal, with no remote operations or real approvals."""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from team import cli, load, write
from workbench import display


def main():
    assets = Path(__file__).resolve().parents[1] / "assets"
    with TemporaryDirectory(prefix="fictional-team-") as folder:

        def run(*args):
            with redirect_stdout(StringIO()) as buf:
                cli(["--root", folder, *args])
            if args[0] in ("show", "ready", "report", "check"):
                print(buf.getvalue().strip())

        def act(key, step, who, version, *parts):
            result = [] if step in ("submit", "withdraw") else ["--result", "pass"]
            evidence = (
                "模拟更换客户端"
                if step == "withdraw"
                else "模拟材料-" + version + "-" + step
            )
            run(
                "record",
                key,
                step,
                "--by",
                who,
                "--ref",
                version,
                "--evidence",
                evidence,
                *result,
                *parts,
            )

        print("虚构演练，仅在临时目录，所有签署、制品和测试均为模拟。")
        print("1. 李四的分身计划，未实际启动代理")
        display(json.loads((assets / "agents.json").read_text(encoding="utf-8-sig")))
        run("init", "--config", str(assets / "wms-multi.yaml"))
        shared = ["--iteration", "S1", "--requirement", "REQ-017@v2"]
        run(
            "create",
            "DEV-17",
            "--title",
            "分批扣减",
            "--role",
            "backend",
            "--flow",
            "delivery",
            "--repo",
            "backend",
            "--scope",
            "backend:src/outbound",
            "--scope",
            "backend:db/migrations",
            *shared,
        )
        run(
            "create",
            "REL-17",
            "--title",
            "联合发布",
            "--role",
            "ops",
            "--flow",
            "release",
            "--repo",
            "backend",
            "--repo",
            "mobile",
            "--joint",
            "--depends",
            "DEV-17",
            *shared,
        )
        run("record", "DEV-17", "start", "--by", "li")
        print("2. 项目经理查看阻塞，执行岗位变更")
        run("report", "--iteration", "S1")
        config = Path(folder) / ".ai-team/project.yaml"
        cfg = load(config)
        cfg["roles"]["backend"]["owner"] = "wang"
        write(config, cfg)
        run("check")
        run(
            "receive",
            "DEV-17",
            "--by",
            "wang",
            "--evidence",
            "模拟交接：代码基线、待补迁移测试与分身状态已核对",
        )
        for step, who in [
            ("submit", "wang"),
            ("review", "sun"),
            ("verify", "zhao"),
            ("accept", "zhang"),
        ]:
            act("DEV-17", step, who, "backend-105")
        run("show", "DEV-17")
        print("3. 首次联合提测通过后，客户端 109 换成 110")
        run("record", "REL-17", "start", "--by", "qian")
        for version, mobile in [("manifest-1", "109"), ("manifest-2", "110")]:
            parts = [
                "--part",
                "backend=backend-105",
                "--part",
                "mobile=android-" + mobile,
            ]
            act("REL-17", "submit", "qian", version, *parts)
            for step, who in [
                ("review", "sun"),
                ("verify", "zhao"),
                ("accept", "zhang"),
                ("authorize", "chen"),
            ]:
                act("REL-17", step, who, version)
            if mobile == "109":
                with redirect_stderr(StringIO()) as err:
                    try:
                        run("ready", "REL-17", *parts[:-1], "mobile=android-110")
                    except SystemExit as e:
                        if e.code != 1 or "制品变化" not in err.getvalue():
                            raise
                    else:
                        raise RuntimeError("未识别换包")
                print(err.getvalue().strip())
                act("REL-17", "withdraw", "qian", version)
                print("4. 撤回旧清单，按新版本重新审核、测试、确认和授权")
        run("ready", "REL-17", *parts)
        act("REL-17", "deploy", "qian", version, *parts)
        run("show", "REL-17")
        run("check")
    print("演练目录已清理。未连接外部系统，未实际部署。")


if __name__ == "__main__":
    main()
