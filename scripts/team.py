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

import assurance as guard
from insights import overview
from workflow import (
    STAGES,
    ACTIONS,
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
        require(
            len(result) == len(node.value), "YAML 出现重复键，请检查角色、步骤和任务"
        )
        return result


def load(path):
    require(not path.is_symlink(), f"不读取符号链接：{path}")
    return mapping(
        yaml.load(path.read_text(encoding="utf-8-sig"), Loader=Loader), path.name
    )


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
    initialize(root, load(source))


def initialize(root, config):
    """Write only a validated configuration into a new collaboration directory."""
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
    require(
        not folder.is_symlink() and folder.resolve() == folder,
        "tasks 目录不能指向其他位置",
    )
    if folder.exists():
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() in (".yaml", ".yml"):
                require(path.suffix == ".yaml", f"{path.name} 应使用 .yaml 后缀")
                tasks[path.stem] = load(path)
    return cfg, tasks, inspect_tasks(cfg, tasks)


def inspect_tasks(cfg, tasks):
    states = validate_all(cfg, tasks)
    for key, task in tasks.items():
        guard.validate_extra(cfg, task)
        state = states[key]
        state["changes"] = guard.version_changes(tasks, task)
        state["transfer"] = guard.transfer_needed(cfg, task, state)
    return states


def role_skills(cfg, role_key):
    if not role_key:
        return []
    return cfg["roles"].get(role_key, {}).get("skills", [])


def print_task_entry(cfg, tasks, states, key):
    task, state = tasks[key], states[key]
    step, role, actor = state["step"], state["role"], state["actor"]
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
    wait_items = [
        f"{dep}（已取消）" if dep in state.get("cancelled_deps", []) else dep
        for dep in state["waiting"]
    ]
    wait = " | 等待 " + ", ".join(wait_items) if wait_items else ""
    print(
        f"{key} {task['title']} | {task['iteration']} {task['requirement']} | "
        f"{label} → {target} | {state['ref'] or '未提交'}{wait}"
    )
    if step not in ("done", "cancelled"):
        skills = role_skills(cfg, role)
        if skills:
            print(f"  建议 Skill：{', '.join(skills)}")
    if state["transfer"]:
        print(
            f"  待接手：{guard.assigned(task)} → {cfg['roles'][task['role']]['owner']}，请先核对工作区、证据与遗留分身"
        )
    if state["changes"]:
        print(
            "  跨版本依赖："
            + ", ".join(state["changes"])
            + " ｜ "
            + next(
                (e["reuse"] for e in task["history"] if "reuse" in e), "需确认复用依据"
            )
        )
    if guard.submitted(task).get("parts"):
        print(
            "  组合制品："
            + " / ".join(f"{k}={v}" for k, v in guard.submitted(task)["parts"].items())
        )
    if last.get("action") == "withdraw":
        print(f"  已撤回：{last['evidence']}，旧结论不适用于新组合")
    if step in STAGES:
        artifact = next(e for e in reversed(task["history"]) if e["action"] == "submit")
        print(f"  交付依据：{artifact['evidence']}")
    if last.get("result") == "return":
        print(f"  退回依据：{last['evidence']}")
    if step == "cancelled":
        print(f"  取消依据：{last['evidence']}")
    for dep in task["depends"]:
        if dep not in state["waiting"]:
            history = tasks[dep]["history"]
            artifact = next(e for e in reversed(history) if e["action"] == "submit")
            print(
                f"  上游 {dep} / {artifact['ref']} / {artifact['evidence']} ｜ 最终记录 {history[-1]['evidence']}"
            )


def report(cfg, tasks, states, keys, member=None):
    print(f"{cfg['id']} / {cfg['name']} / {cfg['mode']} / 本地快照，未联网同步")
    all_conflicts = [msg for t in tasks.values() for msg in conflicts(cfg, t)]
    if member:
        require(member in cfg["members"], f"未知成员 {member}")
        roles = []
        for v in cfg["roles"].values():
            if v["owner"] == member:
                sk = v.get("skills")
                roles.append(
                    f"{v['name']}（Skill: {', '.join(sk)}）" if sk else v["name"]
                )
        print(f"{member}：{'、'.join(roles) or '没有当前岗位'}")
        actionable, following = [], []
        for key in keys:
            task, state = tasks[key], states[key]
            step, role, actor = state["step"], state["role"], state["actor"]
            if step in ("done", "cancelled"):
                continue
            owner = cfg["roles"].get(task["role"], {}).get("owner")
            assigned = cfg["roles"].get(role, {}).get("owner")
            if member not in (assigned, owner) and not (
                state["transfer"] and guard.assigned(task) == member
            ):
                continue
            if (actor == member and not state["waiting"]) or (
                state["transfer"] and member == owner
            ):
                actionable.append(key)
            else:
                following.append(key)
        if actionable:
            print("[待我处理]")
            for key in actionable:
                print_task_entry(cfg, tasks, states, key)
        if following:
            print("[我跟进中 / 等待上游或他人]")
            for key in following:
                print_task_entry(cfg, tasks, states, key)
        count = len(actionable) + len(following)
    else:
        count = 0
        for key in keys:
            print_task_entry(cfg, tasks, states, key)
            count += 1
    print(f"共 {count} 项")
    if all_conflicts:
        print(
            f"注意：项目存在 {len(all_conflicts)} 项独立性冲突，请运行 check 查看详情"
        )


def show_task(cfg, tasks, states, key):
    require(key in tasks, f"未找到任务 {key}")
    task = tasks[key]
    plan = task.get("plan", {})
    print(f"{cfg['id']} / {cfg['name']} / {cfg['mode']} / 本地快照，未联网同步")
    print_task_entry(cfg, tasks, states, key)
    role_info = cfg["roles"].get(task["role"])
    role_desc = (
        f"{role_info['name']} ({task['role']}) / {cfg['members'][role_info['owner']]} ({role_info['owner']})"
        if role_info
        else f"{task['role']}（已停用）"
    )
    print(f"责任岗位：{role_desc}")
    if role_info and role_info.get("skills"):
        print("岗位 Skill：" + ", ".join(role_info["skills"]))
    if plan:
        print(
            f"创建计划：联合提测 {plan['joint']} / 截止 {plan['due'] or '未定'} / 范围 {plan['scope'] or '未登记'}"
        )
    print("涉及仓库：" + ", ".join(task["repos"]))
    gate_text = " → ".join(f"{LABELS[g]}({r})" for g, r in task["gates"].items())
    print(f"审核链路：{gate_text}")
    if task["depends"]:
        print("前置依赖：" + ", ".join(task["depends"]))
    for h in task.get("handoffs", []):
        print(f"接手记录：{h['at']} {h['from']} → {h['to']} ｜ {h['evidence']}")
    print("历史记录：")
    if not task["history"]:
        print("  （暂无事件）")
    for idx, event in enumerate(task["history"], 1):
        who = event["by"]
        who_name = cfg["members"].get(who, who)
        action = event["action"]
        action_label = ACTIONS[action]
        parts = [f"  {idx}. {event['at']} | {who_name} ({who}) | {action_label}"]
        if "parts" in event:
            parts.append(
                "清单 " + ", ".join(k + "=" + v for k, v in event["parts"].items())
            )
        if event.get("ref"):
            parts.append(f"版本 {event['ref']}")
        if event.get("result"):
            parts.append(f"结论 {event['result']}")
        if event.get("evidence"):
            parts.append(f"依据 {event['evidence']}")
        print(" | ".join(parts))
    for msg in conflicts(cfg, task):
        print(f"冲突告警：{msg}")


def impact(tasks, selector):
    matched = {
        k
        for k, t in tasks.items()
        if k == selector
        or selector in (t["requirement"], t["requirement"].split("@")[0])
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
    print(
        "涉及仓库或模块："
        + ", ".join(sorted({r for k in related for r in tasks[k]["repos"]}))
    )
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
    require(a.role in cfg["roles"], "任务角色未配置")
    guard.protect(cfg, task, a)
    tasks[key] = task
    return task


def record(cfg, tasks, states, a):
    require(a.id in tasks, "请指定现有任务")
    task, state = tasks[a.id], states[a.id]
    require(
        not a.part or a.action in ("submit", "deploy"), "仅提交或部署记录可指定 --part"
    )
    require(not a.reuse or a.action == "start", "复用依据仅用于开工")
    if a.action == "withdraw":
        require(state["step"] in STAGES, "只能撤回正在流转的版本")
        require(
            not state["transfer"] and a.by == cfg["roles"][task["role"]]["owner"],
            "仅已接手的经办人可撤回",
        )
        require(
            a.ref == state["ref"] and a.evidence and not a.result,
            "撤回需当前版本与变更依据，不接受签署",
        )
        task["history"].append(
            dict(
                at=guard.stamp(),
                by=a.by,
                action="withdraw",
                ref=a.ref,
                evidence=a.evidence,
            )
        )
        return task
    if a.action == "cancel":
        require(
            state["step"] not in ("done", "cancelled"), "已完成或已取消的任务不能再取消"
        )
        require(not (a.ref or a.result), "cancel 仅需 --by 和 --evidence（取消原因）")
        require(a.evidence, "请提供 --evidence 说明取消原因")
        allowed = {cfg["roles"][task["role"]]["owner"]}
        if state["actor"]:
            allowed.add(state["actor"])
        require(
            a.by in allowed,
            f"取消任务应由经办人或当前步骤负责人执行（允许：{', '.join(sorted(allowed))}）",
        )
        item = dict(
            at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            by=a.by,
            action="cancel",
            evidence=a.evidence,
        )
        task["history"].append(item)
        return task
    require(not state["waiting"], f"前置任务未完成：{state['waiting']}")
    require(
        a.action == state["step"], f"当前步骤是 {state['step']}，不能执行 {a.action}"
    )
    require(state["actor"] is not None, "独立性冲突，请先移交审核岗位")
    require(a.by == state["actor"], f"当前应由 {state['actor']} 执行 {a.action}")
    item = dict(
        at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        by=a.by,
        action=a.action,
    )
    if a.action in ("start", "submit", "deploy") or a.result == "pass":
        require(not state["transfer"], "执行岗位已变更，请新负责人先 receive 确认接手")
    if a.action == "start":
        require(
            not state["changes"] or a.reuse,
            "存在跨版本依赖，确认后用 --reuse 说明复用依据",
        )
        if a.reuse:
            item["reuse"] = a.reuse
        require(not (a.ref or a.evidence or a.result), "start 仅需 --by")
    else:
        require(
            a.ref and a.evidence,
            "请提供 --ref 精确版本和 --evidence 证据位置或退回理由",
        )
        if a.action == "submit":
            require(not a.result, "提交不接受审核结论")
            if (
                task.get("plan", {}).get("joint")
                or a.part
                or guard.submitted(task).get("parts")
            ):
                item["parts"] = guard.parse_parts(task, a.part)
        else:
            require(a.result, "请明确 --result pass 或 return")
            if guard.submitted(task).get("parts"):
                item["parts"] = dict(guard.submitted(task)["parts"])
            if a.action == "deploy" and (a.part or guard.submitted(task).get("parts")):
                guard.compare(task, a.part)
        item.update(ref=a.ref, evidence=a.evidence, result=a.result or "submitted")
    task["history"].append(item)
    return task


def run(root, a):
    cfg, tasks, states = read_project(root)
    if a.command == "check":
        if a.base:
            guard.check_base(
                root, tasks, a.base, lambda raw: yaml.load(raw, Loader=Loader)
            )
        problems = [msg for task in tasks.values() for msg in conflicts(cfg, task)]
        require(not problems, "；".join(problems))
        print(
            f"本地记录校验通过：{len(cfg['roles'])} 个岗位，{len(tasks)} 个任务。未核验真实身份和外部证据。"
        )
        for key, st in sorted(states.items()):
            if st["transfer"]:
                print(f"提示：{key} 待接手确认")
            if st["changes"] and not any("reuse" in e for e in tasks[key]["history"]):
                print(f"提示：{key} 跨版本依赖尚无复用依据")
            if "plan" not in tasks[key]:
                print(f"提示：{key} 为旧任务，无创建基线，请核对 Git 历史")
            if st["step"] not in ("done", "cancelled") and st.get("cancelled_deps"):
                print(
                    f"提示：{key} 依赖已取消任务 {', '.join(st['cancelled_deps'])}，请评估是否同步取消或改建任务。"
                )
    elif a.command == "report":
        overview(cfg, tasks, states, a)
    elif a.command == "ready":
        require(a.id in tasks, "未找到任务")
        guard.readiness(tasks[a.id], states[a.id], a)
    elif a.command == "board":
        report(cfg, tasks, states, sorted(tasks), a.member)
    elif a.command == "show":
        show_task(cfg, tasks, states, a.id)
    elif a.command == "impact":
        report(cfg, tasks, states, impact(tasks, a.selector))
    else:
        new = a.command == "create"
        if a.command == "receive":
            require(a.id in tasks, "未找到任务")
            task = tasks[a.id]
            guard.receive(cfg, task, states[a.id], a)
        else:
            task = create(cfg, tasks, a) if new else record(cfg, tasks, states, a)
        states = inspect_tasks(cfg, tasks)
        problems = conflicts(cfg, task)
        require(not problems, "；".join(problems))
        path = root / "tasks" / (identifier(task["id"]) + ".yaml")
        path.parent.mkdir(exist_ok=True)
        write(path, task, new=new)
        report(cfg, tasks, states, [task["id"]])


def cli(argv=None):
    parser = argparse.ArgumentParser(
        description="多人协作本地记录工具，不连接远端或执行发布"
    )
    parser.add_argument(
        "--root", default=".", type=Path, help="包含 .ai-team 的协作仓库根目录"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="从已确认的配置初始化").add_argument(
        "--config", type=Path, required=True
    )
    sub.add_parser("check", help="检查配置、依赖与事件历史").add_argument(
        "--base", help="已知可信的本地 Git 提交"
    )
    report_cmd = sub.add_parser("report", help="迭代进度、风险与人员负载")
    report_cmd.add_argument("--iteration")
    report_cmd.add_argument("--period", choices=["day", "week", "all"], default="all")
    ready = sub.add_parser("ready", help="核对授权后的联合发布组合")
    ready.add_argument("id")
    ready.add_argument("--part", action="append", required=True)
    receive = sub.add_parser("receive", help="确认执行岗位接手")
    receive.add_argument("id")
    receive.add_argument("--by", required=True)
    receive.add_argument("--evidence", required=True)
    sub.add_parser("board", help="查看本地进度").add_argument("--member")
    sub.add_parser("show", help="查看单个任务的完整历史与依赖").add_argument("id")
    sub.add_parser("impact", help="按任务编号或需求查询下游").add_argument("selector")
    new = sub.add_parser("create", help="创建一项可交接的任务")
    new.add_argument("id")
    for field in ("title", "role", "requirement", "iteration", "flow"):
        new.add_argument("--" + field, required=True)
    new.add_argument("--repo", action="append", required=True)
    new.add_argument("--depends", action="append", default=[])
    new.add_argument(
        "--scope", action="append", default=[], help="仓库:相对路径，可重复"
    )
    new.add_argument("--joint", action="store_true", help="联合提测，每仓均需制品版本")
    new.add_argument("--due", help="截止日 YYYY-MM-DD")
    event = sub.add_parser("record", help="记录真实操作或决定，不发起外部操作")
    event.add_argument("id")
    event.add_argument(
        "action", choices=["start", "submit", "cancel", "withdraw", *STAGES]
    )
    event.add_argument("--by", required=True)
    event.add_argument("--ref")
    event.add_argument("--evidence")
    event.add_argument("--result", choices=["pass", "return"])
    event.add_argument("--reuse", help="跨版本复用依据")
    event.add_argument("--part", action="append", default=[], help="仓库=制品版本")
    a = parser.parse_args(argv)
    try:
        parent = a.root.resolve(strict=True)
        root = parent / ".ai-team"
        require(
            not root.is_symlink() and root.resolve() == root, "协作目录不能指向其他位置"
        )
        if a.command != "init":
            require(
                (root / "project.yaml").is_file(),
                "未找到 .ai-team/project.yaml。请核对协作根目录与同步状态。讨论或沿用工单无需初始化，完整协作可请助手先预览组队方案",
            )
        if a.command == "init":
            init(root, a.config)
        elif a.command in ("record", "create", "receive"):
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
