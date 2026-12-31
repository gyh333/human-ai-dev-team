"""Offline WMS walkthrough. Every identity, document and decision here is synthetic."""

from pathlib import Path
from tempfile import TemporaryDirectory

from team import cli


def main():
    with TemporaryDirectory(prefix="human-ai-dev-team-") as folder:

        def run(*args):
            cli(["--root", folder, *args])

        def record(step, member, version, evidence, result=None):
            decision = ["--result", result] if result else []
            run(
                "record",
                "API-17",
                step,
                "--by",
                member,
                "--ref",
                version,
                "--evidence",
                evidence,
                *decision,
            )

        print("虚构演练 · 仅在临时目录操作，不连接仓库，不代表真实签署或业务测试。")
        config = Path(__file__).resolve().parents[1] / "assets/wms-multi.yaml"
        run("init", "--config", str(config))
        shared = ["--iteration", "S1", "--requirement", "REQ-017@v2"]
        print("\n1. 先确认出库契约，下游服务依赖 API-17")
        run(
            "create",
            "API-17",
            "--title",
            "分批出库契约",
            "--role",
            "architect",
            "--flow",
            "contract",
            "--repo",
            "team",
            *shared,
        )
        run(
            "create",
            "DEV-17",
            "--title",
            "实现批次扣减",
            "--role",
            "backend",
            "--flow",
            "delivery",
            "--repo",
            "backend",
            "--depends",
            "API-17",
            *shared,
        )
        run("record", "API-17", "start", "--by", "li")
        print("\n2. 技术审核后，产品退回未说明旧客户端处理方式的契约")
        record("submit", "li", "api-v2-r1", "模拟契约-r1")
        record("review", "sun", "api-v2-r1", "模拟技术复核-r1", "pass")
        record("accept", "zhang", "api-v2-r1", "缺少旧客户端兼容策略", "return")
        print("\n3. 修订后重新审核和接收，新版本解除下游阻塞")
        record("submit", "li", "api-v2-r2", "模拟契约-r2")
        record("review", "sun", "api-v2-r2", "模拟技术复核-r2", "pass")
        record("accept", "zhang", "api-v2-r2", "模拟验收-r2", "pass")
        print("\n4. 李四以兼任的后端岗位接手，从待办读取上游版本")
        run("board", "--member", "li")
        run("impact", "API-17")
        run("check")
    print("演练结束，临时资料已自动清理。")


if __name__ == "__main__":
    main()
