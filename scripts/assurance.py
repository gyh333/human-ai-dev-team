"""Additional checks for team workflows. Read only except for explicit task changes."""

from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import PurePosixPath
import subprocess

from workflow import fields, identifier, mapping, require, text


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def scope(value):
    value = text(value, "范围")
    path = PurePosixPath(value)
    require(
        not path.is_absolute()
        and ".." not in path.parts
        and "\\" not in value
        and ":" not in value
        and "*" not in value,
        "范围请使用仓库内相对路径，无通配符",
    )
    return path.as_posix().casefold()


def overlap(a, b):
    a, b = PurePosixPath(scope(a)), PurePosixPath(scope(b))
    return a == b or a in b.parents or b in a.parents


def plan_hash(task):
    # New tasks carry an accidental-edit check. A trusted Git base is still needed for audit.
    plan = {
        k: v for k, v in task.items() if k not in ("history", "handoffs", "baseline")
    }
    plan["gates"] = list(plan["gates"].items())
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def protect(cfg, task, args):
    task["plan"] = dict(
        owner=cfg["roles"][task["role"]]["owner"],
        joint=args.joint,
        scope=args.scope,
        due=args.due,
    )
    task["baseline"] = plan_hash(task)
    task["handoffs"] = []


def assigned(task):
    transfers = task.get("handoffs", [])
    if transfers:
        return transfers[-1]["to"]
    if "plan" in task:
        return task["plan"]["owner"]
    return next(
        (
            e["by"]
            for e in reversed(task["history"])
            if e["action"] in ("submit", "start")
        ),
        None,
    )


def transfer_needed(cfg, task, state):
    if state["step"] in ("done", "cancelled"):
        return False
    owner = assigned(task)
    return owner and cfg["roles"][task["role"]]["owner"] != owner


def receive(cfg, task, state, a):
    require(transfer_needed(cfg, task, state), "暂无待接手的执行岗位变更")
    owner = cfg["roles"][task["role"]]["owner"]
    require(a.by == owner, f"应由新负责人 {owner} 确认接手")
    task.setdefault("handoffs", []).append(
        {
            "from": assigned(task),
            "to": owner,
            "at": stamp(),
            "evidence": text(a.evidence, "交接依据"),
        }
    )


def validate_extra(cfg, task):
    if "plan" in task or "baseline" in task:
        p = mapping(task.get("plan"), "创建计划")
        fields(p, "owner", "joint", "scope", "due")
        require(
            task.get("baseline") == plan_hash(task),
            "审核链或任务计划与创建基线不一致，请核对 Git 差异",
        )
        require(identifier(p["owner"]) in cfg["members"], "原负责人不在名册")
        require(
            type(p["joint"]) is bool and isinstance(p["scope"], list),
            "核对联合提测标记与修改范围",
        )
        if p["joint"]:
            require("verify" in task["gates"], "联合提测需要独立验证")
        for item in p["scope"]:
            repo, _, path = text(item, "范围").partition(":")
            require(repo in task["repos"], "范围应为已选仓库名:相对路径")
            scope(path)
        if p["due"] is not None:
            date.fromisoformat(text(p["due"], "截止日期"))
    previous = task.get("plan", {}).get("owner")
    require(isinstance(task.get("handoffs", []), list), "移交记录应为列表")
    for item in task.get("handoffs", []):
        fields(item, "from", "to", "at", "evidence")
        for k in ("from", "to"):
            require(identifier(item[k]) in cfg["members"], "移交人未登记")
        require(previous is None or item["from"] == previous, "岗位移交顺序异常")
        previous = item["to"]
        text(item["evidence"], "接手依据")
        require(
            datetime.fromisoformat(text(item["at"], "时间")).tzinfo is not None,
            "移交日期缺时区",
        )
    for event in task["history"]:
        if event["action"] == "submit" and (
            task.get("plan", {}).get("joint") or "parts" in event
        ):
            components(task, event.get("parts"))


def version_changes(tasks, task):
    name = task["requirement"].split("@")[0]
    return [
        k + " / " + tasks[k]["requirement"]
        for k in task["depends"]
        if tasks[k]["requirement"].split("@")[0] == name
        and tasks[k]["requirement"] != task["requirement"]
    ]


def components(task, parts):
    mapping(parts, "联合提测清单（用 --part 仓库=版本）")
    require(set(task["repos"]) == set(parts), "清单必须逐一覆盖所有任务仓库")
    for v in parts.values():
        text(v, "制品版本")
    return parts


def parse_parts(task, items):
    result = {}
    for pair in items:
        repo, _, value = pair.partition("=")
        require(repo not in result, "清单中仓库重复")
        result[repo] = value
    return components(task, result)


def submitted(task):
    return next((e for e in reversed(task["history"]) if e["action"] == "submit"), {})


def compare(task, items):
    expected = submitted(task).get("parts")
    require(expected, "没有可比对的联合清单，请先核对原始提测证据")
    actual = parse_parts(task, items)
    changes = [k for k in expected if expected[k] != actual[k]]
    require(
        not changes,
        "制品变化 " + ", ".join(changes) + "，原测试与授权不覆盖新组合，需重新提测",
    )


def readiness(task, state, args):
    require(not state["transfer"], "执行岗位变更，请先确认接手")
    require(state["step"] != "deploy" or state["actor"], "部署存在独立性冲突")
    require("authorize" in task["gates"], "未配置发布授权，不能判断发布就绪")
    compare(task, args.part)
    step = state["step"]
    if step != "deploy" and not (step == "done" and "deploy" not in task["gates"]):
        require(False, f"当前步骤 {step}，不在授权后待发布阶段")
    print(
        f"{task['id']} / {state['ref']} 清单一致，已记录审核、验证、验收与授权。仍需人工核对环境、授权窗口、恢复条件和原始证据。未执行部署。"
    )


def check_base(root, tasks, base, loader):
    """Compare committed task snapshots without a checkout or any network operation."""

    def git(*args):
        p = subprocess.run(
            ["git", "--no-optional-locks", *args], cwd=root.parent, capture_output=True
        )
        require(p.returncode == 0, "无法读取 Git 基线，请核对本地提交、分支和目录")
        return p.stdout.decode("utf8")

    commit = git(
        "rev-parse", "--verify", "--end-of-options", base + "^{commit}"
    ).strip()
    prefix = git("rev-parse", "--show-prefix").rstrip("\n")
    paths = git(
        "ls-tree", "-r", "-z", "--name-only", commit, "--", ".ai-team/tasks"
    ).split("\0")
    count = 0
    for path in paths:
        if not path.endswith(".yaml"):
            continue
        key = PurePosixPath(path).stem
        require(key in tasks, f"Git 基线任务 {key} 被删除")
        old = loader(git("show", f"{commit}:{prefix}{path}"))
        new = tasks[key]
        require(
            isinstance(old, dict) and isinstance(old.get("gates"), dict),
            f"无法解析基线任务 {key}",
        )
        require(
            plan_hash(old) == plan_hash(new)
            and old.get("baseline") == new.get("baseline"),
            f"{key} 计划或审核链相对 Git 基线改变",
        )
        for field in ("history", "handoffs"):
            prior = old.get(field, [])
            require(
                isinstance(prior, list) and new.get(field, [])[: len(prior)] == prior,
                f"{key} 的 {field} 记录相对 Git 基线被改写",
            )
        count += 1
    print(
        f"Git 基线 {commit}：核对 {count} 个既有任务，新增 {len(tasks) - count} 个，新增计划需单独评审。"
    )
