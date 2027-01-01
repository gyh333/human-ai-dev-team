"""Offline planning and optional personal checkpoints. Never launches agents."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from graphlib import TopologicalSorter
from assurance import overlap, scope, stamp
from workflow import fields, identifier, mapping, require, skill_id, text
from onboard import unique


def validate(plan):
    fields(plan, "member", "task", "requirement", "contract", "next", "agents")
    for k in ("member", "task", "requirement", "contract", "next"):
        text(plan[k], k)
    agents = mapping(plan["agents"], "分身")
    graph = {}
    writes = []
    for key, a in agents.items():
        identifier(key)
        fields(
            a, "role", "status", "after", "write", "skills", "used", "missing", "result"
        )
        for k in ("role", "status", "result"):
            text(a[k], k)
        for k in ("after", "write", "skills", "used", "missing"):
            require(isinstance(a[k], list), f"{key} 的 {k} 应为列表")
            for x in a[k]:
                text(x, k)
            require(len(set(a[k])) == len(a[k]), f"{key} {k} 重复")
        require(
            a["status"] in ("planned", "running", "blocked", "done", "stale"),
            f"{key} 状态未知",
        )
        for s in a["skills"] + a["used"] + a["missing"]:
            skill_id(s)
        used, missing = set(a["used"]), set(a["missing"])
        require(
            not used & missing and (used | missing) <= set(a["skills"]),
            f"{key} Skill 回报冲突或未列入分工",
        )
        if a["status"] == "done":
            require(
                used | missing == set(a["skills"]),
                f"{key} 需回报每个 Skill 实际使用或缺失情况",
            )
        for path in a["write"]:
            resolved = scope(path)
            require(
                not set(resolved.split("/")) & {".ai-team", ".git"} and resolved != ".",
                "不得分派协作记录、Git 或全仓写入",
            )
            for other, otherpath in writes:
                require(
                    other == key or not overlap(path, otherpath),
                    f"写入范围重叠 {key} / {other}：{path}",
                )
            writes.append((key, path))
        graph[key] = a["after"]
    order = list(TopologicalSorter(graph).static_order())
    for k in order:
        require(k in agents, f"前置分身 {k} 不存在")
        a = agents[k]
        waiting = [other for other in a["after"] if agents[other]["status"] != "done"]
        require(
            not waiting or a["status"] not in ("running", "done"), f"{k} 前置分身未完成"
        )
    return order


def display(plan):
    order = validate(plan)
    print(
        f"{plan['member']} / {plan['task']} / {plan['requirement']} / {plan['contract']}"
    )
    for k in order:
        a = plan["agents"][k]
        waiting = [v for v in a["after"] if plan["agents"][v]["status"] != "done"]
        state = (
            "等待 " + ",".join(waiting)
            if waiting
            else "可派发"
            if a["status"] == "planned"
            else a["status"]
        )
        path = "写入 " + ", ".join(a["write"]) if a["write"] else "只读"
        print(f"{k} {a['role']} ｜ {state} ｜ {path}")
        print(
            f"  推荐 {', '.join(a['skills']) or '无'} / 自报已用 {', '.join(a['used']) or '无'} / 缺失 {', '.join(a['missing']) or '未报告'} ｜ {a['result']}"
        )
    print("下一步：" + plan["next"])
    print("仅为本机分工或历史快照，未启动分身，不能代替实际验证和真人签署。")


def snapshot(root, watch, restoring=False):
    def git(*args):
        p = subprocess.run(
            ["git", "--no-optional-locks", *args], cwd=root, capture_output=True
        )
        require(p.returncode == 0, "无法读取本地 Git 基线，请核对仓库和提交")
        return p.stdout.decode("utf8").strip()

    status = git("status", "--porcelain=v1", "--untracked-files=normal", "--", ".")
    tracked = {}
    for path in watch:
        try:
            resolved = path.resolve(strict=True)
            require(resolved.is_file(), f"需要普通文件：{path}")
            tracked[str(resolved)] = sha256(resolved.read_bytes()).hexdigest()
        except OSError:
            if not restoring:
                raise
            tracked[str(path.absolute())] = None
            print(f"需复核：无法读取原始材料 {path}")
    return dict(
        root=str(root),
        branch=git("rev-parse", "--abbrev-ref", "HEAD"),
        commit=git("rev-parse", "HEAD"),
        dirty=bool(status),
        watched=tracked,
    )


def cli():
    p = argparse.ArgumentParser(
        description="分身分工与个人工作恢复，JSON 由助手通过标准输入提供"
    )
    actions = p.add_subparsers(dest="cmd", required=True)
    actions.add_parser("plan", help="只读核对分身依赖和写入边界")
    for cmd in ("save", "resume"):
        sub = actions.add_parser(cmd)
        sub.add_argument("--root", required=True, type=Path)
        sub.add_argument("--file", required=True, type=Path)
        sub.add_argument("--watch", action="append", type=Path, default=[])
    args = p.parse_args()
    try:
        if args.cmd != "resume":
            plan = json.loads(
                sys.stdin.buffer.read().decode("utf-8-sig"), object_pairs_hook=unique
            )
            display(plan)
            if args.cmd == "plan":
                return
        root = args.root.resolve(strict=True)
        state = snapshot(root, args.watch, args.cmd == "resume")
        if args.cmd == "save":
            file = args.file.resolve()
            git_root = Path(
                subprocess.check_output(
                    ["git", "--no-optional-locks", "rev-parse", "--show-toplevel"],
                    cwd=root,
                )
                .decode("utf8")
                .strip()
            ).resolve()
            require(
                not file.is_relative_to(git_root)
                and ".ai-team" not in [s.casefold() for s in file.parts],
                "个人快照请放在仓库外的私有目录",
            )
            require(
                not args.file.is_symlink() and not file.exists(), "请使用新的快照文件名"
            )
            with file.open("x", encoding="utf8") as f:
                json.dump(
                    dict(saved=stamp(), state=state, plan=plan),
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            print("已保存本机快照，未共享。")
        else:
            old = json.loads(
                args.file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique
            )
            fields(old, "saved", "state", "plan")
            baseline = mapping(old["state"], "基线")
            fields(baseline, *state)
            print(
                f"历史快照 {old['saved']} / {baseline['branch']} / {baseline['commit']}"
            )
            changes = [k for k in state if state[k] != baseline[k]]
            if changes or state["dirty"] or baseline["dirty"]:
                print(
                    f"需复核：基线差异 {changes}，保存时有改动 {baseline['dirty']}，当前有改动 {state['dirty']}。旧验证不能直接沿用。"
                )
            else:
                print("所查基线未变，仍须核对任务来源、版本与实际测试条件。")
            display(old["plan"])
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as e:
        p.exit(1, f"未完成：{e}\n")


if __name__ == "__main__":
    cli()
