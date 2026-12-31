"""Local, offline helper for human-ai-dev-team. It never approves or deploys on its own."""

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile

try:
    import yaml
except ImportError:
    sys.exit("请先安装 requirements.txt 中的 PyYAML，或按 SKILL.md 使用资料只读模式。")

from workflow import (
    STAGES,
    LABELS,
    conflicts,
    identifier,
    mapping,
    require,
    validate_all,
    validate_project,
)


class Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        require(len(result) == len(node.value), "YAML 出现重复键，请检查角色、步骤和任务")
        return result


def load(path):
    require(not path.is_symlink(), f"不读取符号链接：{path}")
    return mapping(yaml.load(path.read_text(encoding="utf-8-sig"), Loader=Loader), path.name)


def write(path, data, *, new=False):
    raw = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110)
    if new:
        require(not path.exists(), f"文件已存在：{path.name}")
        with path.open("x", encoding="utf-8", newline="\n") as file:
            file.write(raw)
        return
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", dir=path.parent, delete=False, encoding="utf-8", newline="\n"
        ) as file:
            tmp = Path(file.name)
            file.write(raw)
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def init(root, source):
    config = load(source)
    validate_project(config)
    require(not root.exists(), f"已有 {root}，拒绝覆盖")
    root.mkdir()  # Exclusive: never merge or overwrite an existing collaboration directory.
    for folder in (
        "tasks",
        "requirements",
        "contracts",
        "reviews",
        "testing",
        "releases",
        "changes",
        "knowledge",
    ):
        (root / folder).mkdir()
    write(root / "project.yaml", config, new=True)
    print(f"已初始化 {config['name']} ({config['mode']})：{root}")


def read_project(root):
    cfg = load(root / "project.yaml")
    tasks = {}
    folder = root / "tasks"
    require(not folder.is_symlink() and folder.resolve() == folder, "tasks 目录不能指向其他位置")
    if folder.exists():
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() in (".yaml", ".yml"):
                require(path.suffix == ".yaml", f"{path.name} 应使用 .yaml 后缀")
                tasks[path.stem] = load(path)
    return cfg, tasks, validate_all(cfg, tasks)


def report(cfg, tasks, states, keys, member=None):
    print(f"{cfg['id']} / {cfg['name']} / {cfg['mode']} / 本地快照，未联网同步")
    if member:
        require(member in cfg["members"], f"未知成员 {member}")
        roles = [v["name"] for v in cfg["roles"].values() if v["owner"] == member]
        print(f"{member}：{'、'.join(roles) or '没有当前岗位'}")
    count = 0
    for key in keys:
        task, state = tasks[key], states[key]
        step, role, actor = state["step"], state["role"], state["actor"]
        assigned = cfg["roles"].get(role, {}).get("owner")
        if member and member not in (assigned, cfg["roles"].get(task["role"], {}).get("owner")):
            continue
        if member and step == "done":
            continue
        last = task["history"][-1] if task["history"] else {}
        label = "已退回" if last.get("result") == "return" else LABELS[step]
        target = "已归档"
        if role:
            name = cfg["roles"][role]["name"]
            target = (
                f"{name} / {cfg['members'][actor]} ({actor})"
                if actor
                else f"{name} / 独立性冲突，需重新分派"
            )
        wait = " | 等待 " + ", ".join(state["waiting"]) if state["waiting"] else ""
        print(
            f"{key} {task['title']} | {task['iteration']} {task['requirement']} | "
            f"{label} → {target} | {state['ref'] or '未提交'}{wait}"
        )
        if step in STAGES:
            artifact = next(e for e in reversed(task["history"]) if e["action"] == "submit")
            print(f"  交付依据：{artifact['evidence']}")
        if last.get("result") == "return":
            print(f"  退回依据：{last['evidence']}")
        for dep in task["depends"]:
            if dep not in state["waiting"]:
                history = tasks[dep]["history"]
                artifact = next(e for e in reversed(history) if e["action"] == "submit")
                print(
                    f"  上游 {dep} / {artifact['ref']} / {artifact['evidence']} ｜ 最终记录 {history[-1]['evidence']}"
                )
        count += 1
    print(f"共 {count} 项")


def impact(tasks, selector):
    matched = {
        k
        for k, t in tasks.items()
        if k == selector or selector in (t["requirement"], t["requirement"].split("@")[0])
    }
    require(matched, f"未找到 {selector}")
    related = matched.copy()
    while True:
        children = {k for k, t in tasks.items() if related.intersection(t["depends"])}
        if children <= related:
            break
        related |= children
    print("直接关联：" + ", ".join(sorted(matched)))
    print("下游依赖：" + (", ".join(sorted(related - matched)) or "无"))
    print("涉及执行岗位：" + ", ".join(sorted({tasks[k]["role"] for k in related})))
    print("涉及仓库或模块：" + ", ".join(sorted({r for k in related for r in tasks[k]["repos"]})))
    return sorted(related)


def create(cfg, tasks, a):
    key = identifier(a.id)
    require(key not in tasks, f"{key} 已存在")
    require(a.flow in cfg["flows"], "未知流程，检查 project.yaml 的 flows")
    task = dict(
        id=key,
        title=a.title,
        requirement=a.requirement,
        iteration=a.iteration,
        role=a.role,
        repos=a.repo,
        depends=a.depends,
        gates=cfg["flows"][a.flow],
        history=[],
    )
    tasks[key] = task
    return task


def record(tasks, states, a):
    require(a.id in tasks, "请指定现有任务")
    task, state = tasks[a.id], states[a.id]
    require(not state["waiting"], f"前置任务未完成：{state['waiting']}")
    require(a.action == state["step"], f"当前步骤是 {state['step']}，不能执行 {a.action}")
    require(state["actor"] is not None, "独立性冲突，请先移交审核岗位")
    require(a.by == state["actor"], f"当前应由 {state['actor']} 执行 {a.action}")
    item = dict(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), by=a.by, action=a.action)
    if a.action == "start":
        require(not (a.ref or a.evidence or a.result), "start 仅需 --by")
    else:
        require(a.ref and a.evidence, "请提供 --ref 精确版本和 --evidence 证据位置或退回理由")
        if a.action == "submit":
            require(not a.result, "提交不接受审核结论")
        else:
            require(a.result, "请明确 --result pass 或 return")
        item.update(ref=a.ref, evidence=a.evidence, result=a.result or "submitted")
    task["history"].append(item)
    return task


def run(root, a):
    cfg, tasks, states = read_project(root)
    if a.command == "check":
        problems = [msg for task in tasks.values() for msg in conflicts(cfg, task)]
        require(not problems, "；".join(problems))
        print(
            f"本地记录校验通过：{len(cfg['roles'])} 个岗位，{len(tasks)} 个任务。未核验真实身份和外部证据。"
        )
    elif a.command == "board":
        report(cfg, tasks, states, sorted(tasks), a.member)
    elif a.command == "impact":
        report(cfg, tasks, states, impact(tasks, a.selector))
    else:
        new = a.command == "create"
        task = create(cfg, tasks, a) if new else record(tasks, states, a)
        states = validate_all(cfg, tasks)
        problems = conflicts(cfg, task)
        require(not problems, "；".join(problems))
        path = root / "tasks" / (identifier(task["id"]) + ".yaml")
        path.parent.mkdir(exist_ok=True)
        write(path, task, new=new)
        report(cfg, tasks, states, [task["id"]])


def cli(argv=None):
    parser = argparse.ArgumentParser(description="多人协作本地记录工具，不连接远端或执行发布")
    parser.add_argument("--root", default=".", type=Path, help="包含 .ai-team 的协作仓库根目录")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="从已确认的配置初始化").add_argument(
        "--config", type=Path, required=True
    )
    sub.add_parser("check", help="检查配置、依赖与事件历史")
    sub.add_parser("board", help="查看本地进度").add_argument("--member")
    sub.add_parser("impact", help="按任务编号或需求查询下游").add_argument("selector")
    new = sub.add_parser("create", help="创建一项可交接的任务")
    new.add_argument("id")
    for field in ("title", "role", "requirement", "iteration", "flow"):
        new.add_argument("--" + field, required=True)
    new.add_argument("--repo", action="append", required=True)
    new.add_argument("--depends", action="append", default=[])
    event = sub.add_parser("record", help="记录真实操作或决定，不发起外部操作")
    event.add_argument("id")
    event.add_argument("action", choices=["start", "submit", *STAGES])
    event.add_argument("--by", required=True)
    event.add_argument("--ref")
    event.add_argument("--evidence")
    event.add_argument("--result", choices=["pass", "return"])
    a = parser.parse_args(argv)
    try:
        parent = a.root.resolve(strict=True)
        root = parent / ".ai-team"
        require(not root.is_symlink() and root.resolve() == root, "协作目录不能指向其他位置")
        if a.command != "init":
            require(
                (root / "project.yaml").is_file(),
                "未找到 .ai-team/project.yaml，请检查 --root 或先初始化",
            )
        if a.command == "init":
            init(root, a.config)
        elif a.command in ("record", "create"):
            lock = root / ".write-lock"
            lock.mkdir()
            try:
                run(root, a)
            finally:
                lock.rmdir()
        else:
            run(root, a)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.exit(1, f"未完成：{exc}\n")


if __name__ == "__main__":
    cli()
