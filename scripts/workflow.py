"""Validate project data and replay version-bound handoffs. No network or Git mutations."""

from datetime import datetime
import re
from graphlib import TopologicalSorter, CycleError

STAGES = {
    "review": "技术审核",
    "verify": "独立验证",
    "accept": "业务确认",
    "authorize": "发布授权",
    "deploy": "部署结果",
}
LABELS = {
    "start": "待开始",
    "submit": "待交付",
    **STAGES,
    "done": "已完成",
    "cancelled": "已取消",
}


ACTIONS = {
    **STAGES,
    "start": "已开始",
    "submit": "已提交",
    "cancel": "已取消",
    "withdraw": "已撤回",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def mapping(value, name):
    require(isinstance(value, dict) and value, f"{name} 应为非空映射")
    return value


def fields(obj, *expected):
    mapping(obj, "记录")
    diff = set(obj) ^ set(expected)
    require(not diff, f"缺失或多余字段：{', '.join(sorted(map(str, diff)))}")


def text(value, label):
    require(
        isinstance(value, str)
        and value.strip() == value
        and value
        and value.isprintable(),
        f"{label} 需要单行非空文本，数字等值请加引号",
    )
    return value


def identifier(value):
    text(value, "ID")
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value)
        and not re.fullmatch(r"(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", value, re.I),
        f"非法 ID {value!r}，请用英文字母、数字、下划线、短横线",
    )
    return value


def skill_id(value):
    text(value, "Skill 名称")
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value)
        and not re.fullmatch(r"(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", value, re.I),
        f"非法 Skill 名称 {value!r}，请用英文字母、数字、点、下划线或短横线",
    )
    return value


def check_flow(flow):
    mapping(flow, "审核步骤")
    require(all(k in STAGES for k in flow), f"未知步骤，支持 {list(STAGES)}")
    require(list(flow) == [k for k in STAGES if k in flow], "审核步骤顺序有误")
    require("deploy" not in flow or "authorize" in flow, "部署记录必须在授权之后")
    if "authorize" in flow:
        require(
            set(STAGES) - {"deploy"} <= flow.keys(),
            "发布授权前必须审核、验证和业务确认",
        )
    for role in flow.values():
        identifier(role)


def validate_project(cfg):
    fields(
        cfg, "schema", "id", "name", "mode", "repositories", "members", "roles", "flows"
    )
    require(type(cfg["schema"]) is int and cfg["schema"] == 1, "不支持的项目 schema")
    identifier(cfg["id"])
    text(cfg["name"], "项目名")
    require(cfg["mode"] in ("mono", "multi"), "mode 必须是 mono 或 multi")
    for name in ["repositories", "members", "roles", "flows"]:
        keys = mapping(cfg[name], name).keys()
        require(
            len({identifier(k).lower() for k in keys}) == len(keys),
            f"{name} 的 ID 大小写冲突",
        )
    for member in cfg["members"].values():
        text(member, "成员名")
    for loc in cfg["repositories"].values():
        text(loc, "仓库定位")
        if cfg["mode"] == "mono":
            require(
                not re.search(r"(^/|:|\\|(^|/)\.\.(/|$))", loc),
                f"单仓库需填相对目录：{loc}",
            )
        else:
            require(
                not re.search(r"://[^/]*@|[?#]", loc), "请移除仓库 URL 中的凭据或参数"
            )
    for key, role in cfg["roles"].items():
        mapping(role, f"角色 {key}")
        extra = set(role) - {"name", "owner", "skills"}
        missing = {"name", "owner"} - set(role)
        require(
            not extra and not missing,
            f"缺失或多余字段：{', '.join(sorted(map(str, extra | missing)))}",
        )
        text(role["name"], "角色名")
        require(identifier(role["owner"]) in cfg["members"], f"{key} 负责人未登记")
        if "skills" in role:
            skills = role["skills"]
            require(
                isinstance(skills, list) and skills, f"{key} 的 skills 应为非空列表"
            )
            require(
                len({skill_id(s).lower() for s in skills}) == len(skills),
                f"{key} 的 skills 存在重复项",
            )
    for name, flow in cfg["flows"].items():
        check_flow(flow)
        owners = set()
        for role in flow.values():
            require(role in cfg["roles"], f"{name} 未配置角色 {role}")
            person = cfg["roles"][role]["owner"]
            require(person not in owners, f"{name} 的多个独立步骤指向同一人 {person}")
            owners.add(person)


def current(task):
    """Replay the entire history. Prior rounds stay visible but cannot approve a new artifact."""
    step, ref = "start", None
    versions, authors, signers = set(), set(), set()
    parts = None
    stages = list(task["gates"]) + ["done"]
    require(isinstance(task["history"], list), "history 必须是列表")
    for event in task["history"]:
        mapping(event, "事件")
        action = text(event.get("action"), "action")
        who = identifier(event.get("by"))
        stamp = datetime.fromisoformat(text(event.get("at"), "at"))
        require(stamp.tzinfo is not None, "事件时间应含时区")
        require(step not in ("done", "cancelled"), "已完成或已取消的任务不可追加事件")
        if action == "withdraw":
            fields(event, "at", "by", "action", "ref", "evidence")
            require(step in STAGES and event["ref"] == ref, "待撤回版本不符")
            text(event["evidence"], "撤回依据")
            step = "submit"
            continue
        if action == "cancel":
            fields(event, "at", "by", "action", "evidence")
            text(event["evidence"], "取消说明")
            step = "cancelled"
            continue
        if action == "start":
            fields(
                event, "at", "by", "action", *(["reuse"] if "reuse" in event else [])
            )
            if "reuse" in event:
                text(event["reuse"], "跨版复用依据")
            require(step == "start", "不能重复开始任务")
            authors.add(who)
            step = "submit"
            continue
        fields(
            event,
            "at",
            "by",
            "action",
            "ref",
            "evidence",
            "result",
            *(["parts"] if "parts" in event else []),
        )
        require(action == step, f"当前应执行 {step}，不能执行 {action}")
        text(event["evidence"], "依据或退回说明")
        ver = text(event["ref"], "制品或文档版本")
        if action == "submit":
            require(event["result"] == "submitted", "提交事件结果错误")
            require(ver not in versions, "退回后必须以新版本重新提交")
            parts = event.get("parts")
            versions.add(ver)
            authors.add(who)
            signers.clear()
            ref, step = ver, stages[0]
        else:
            require(step in STAGES, "当前任务不可追加此事件")
            require(
                event.get("parts") == parts,
                "审核对应的制品清单与提交不符，请核对历史记录",
            )
            require(ver == ref, f"版本不符，当前版本为 {ref}")
            blocked = signers if action == "deploy" else authors | signers
            require(who not in blocked, f"{who} 不能自审或重复承担独立步骤")
            require(event["result"] in ("pass", "return"), "结果必须是 pass 或 return")
            signers.add(who)
            step = (
                "submit"
                if event["result"] == "return"
                else stages[stages.index(step) + 1]
            )
    return step, ref, authors, signers


def pending(cfg, task):
    step, ref, authors, signers = current(task)
    if step in ("done", "cancelled"):
        return step, ref, None, None
    role = task["gates"].get(step, task["role"])
    require(role in cfg["roles"], f"待办角色 {role} 未配置")
    actor = cfg["roles"][role]["owner"]
    blocked = signers if step == "deploy" else authors | signers
    if step in STAGES and actor in blocked:
        return step, ref, role, None
    return step, ref, role, actor


def validate_task(cfg, task):
    fields(
        task,
        "id",
        "title",
        "requirement",
        "iteration",
        "role",
        "repos",
        "depends",
        "gates",
        "history",
        *(key for key in ("plan", "baseline", "handoffs") if key in task),
    )
    identifier(task["id"])
    identifier(task["role"])
    text(task["title"], "任务名称")
    text(task["iteration"], "迭代")
    requirement = text(task["requirement"], "需求")
    require(re.fullmatch(r"[^@\s]+@[^@\s]+", requirement), "需求请用 编号@版本")
    check_flow(task["gates"])
    for key in ("repos", "depends"):
        items = task[key]
        require(
            isinstance(items, list) and (items or key == "depends"), f"检查 {key} 列表"
        )
        require(len({identifier(v) for v in items}) == len(items), f"{key} 有重复项")
    step, _, _, _ = pending(cfg, task)
    for event in task["history"]:
        require(
            event["by"] in cfg["members"],
            f"成员 {event['by']} 不在名册中，请核查历史身份",
        )
    if step not in ("done", "cancelled"):
        for role in [task["role"], *task["gates"].values()]:
            require(role in cfg["roles"], f"未完成任务依赖角色 {role}，请先移交")
        for repo in task["repos"]:
            require(repo in cfg["repositories"], f"未知仓库或模块 {repo}")


def validate_all(cfg, tasks):
    validate_project(cfg)
    require(len({k.lower() for k in tasks}) == len(tasks), "任务编号大小写冲突")
    for key, task in tasks.items():
        try:
            validate_task(cfg, task)
            require(key == task["id"], "文件名与任务编号不符")
            for dep in task["depends"]:
                require(dep in tasks, f"找不到依赖 {dep}")
        except ValueError as exc:
            raise ValueError(f"{key} / {exc}") from exc
    try:
        order = TopologicalSorter(
            {k: t["depends"] for k, t in tasks.items()}
        ).static_order()
        states = {}
        for key in order:
            task = tasks[key]
            step, ref, role, actor = pending(cfg, task)
            waiting = [k for k in task["depends"] if states[k]["step"] != "done"]
            cancelled_deps = [
                k for k in task["depends"] if states[k]["step"] == "cancelled"
            ]
            require(
                not waiting or step in ("start", "cancelled"),
                f"{key} 的依赖未完成，不能开工",
            )
            states[key] = dict(
                step=step,
                ref=ref,
                role=role,
                actor=actor,
                waiting=waiting,
                cancelled_deps=cancelled_deps,
            )
        return states
    except CycleError as exc:
        raise ValueError(f"循环依赖：{' -> '.join(exc.args[1])}") from exc


def conflicts(cfg, task):
    """Spot loss of independence before a handoff, including after a role transfer."""
    step, _, authors, signers = current(task)
    if step in ("done", "cancelled"):
        return []
    gates = list(task["gates"])
    if step in gates:
        gates = gates[gates.index(step) :]
    else:
        authors = {cfg["roles"][task["role"]]["owner"]}
        authors.update(
            e["by"] for e in task["history"] if e["action"] in ("start", "submit")
        )
        signers = set()
    problems = []
    seen_signers = set(signers)
    for gate in gates:
        actor = cfg["roles"][task["gates"][gate]]["owner"]
        blocked = seen_signers if gate == "deploy" else authors | seen_signers
        if actor in blocked:
            problems.append(
                f"{task['id']} / {gate} 独立性冲突：{actor}，需其他合格真人接手"
            )
        seen_signers.add(actor)
    return problems
