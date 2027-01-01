"""The assistant interprets natural language. This helper previews its structured draft."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from workflow import STAGES, conflicts, fields, mapping, require, validate_project

# Keep technical choices project-specific. These are editable role defaults.
ROLES = {
    "pm": ("项目经理", "writing-plans"),
    "product": ("产品经理", "agile-product-owner"),
    "architect": ("系统架构师", "api-designer"),
    "design": ("UI 设计师", "ui-ux-pro-max"),
    "backend": ("后端开发", ""),
    "web": ("前端开发", ""),
    "mobile": ("移动端开发", ""),
    "android": ("Android 开发", ""),
    "ios": ("iOS 开发", ""),
    "dev": ("开发", ""),
    "reviewer": ("技术复核", "code-review-and-quality"),
    "qa": ("独立测试", "verification-before-completion"),
    "ops": ("运维", "systematic-debugging"),
    "approver": ("发布审批", ""),
}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"草案中存在重复键 {key}，请先确认唯一负责人")
        result[key] = value
    return result


def locate(folder):
    """Search only the given directory and ancestors within its Git boundary."""
    folder = folder.resolve(strict=True)
    require(folder.is_dir(), "请选择已存在的业务或协作根目录")
    for current in (folder, *folder.parents):
        target = current / ".ai-team"
        require(
            not target.is_symlink() and target.resolve() == target,
            "协作目录不能指向其他位置",
        )
        if target.exists():
            project = target / "project.yaml"
            require(
                project.is_file() and not project.is_symlink(),
                "已有协作目录但配置缺失或异常，请检查分支与同步情况，不要重新初始化",
            )
            return folder, target
        if (current / ".git").exists():
            break
    return folder, None


def compile_draft(draft):
    fields(draft, "id", "name", "mode", "repositories", "members", "roles", "flows")
    cfg = dict(draft, schema=1, roles={}, flows={})
    for key, entry in mapping(draft["roles"], "岗位").items():
        if isinstance(entry, str):
            require(key in ROLES, f"自定义岗位 {key} 需要提供 name、owner")
            name, skill = ROLES[key]
            entry = {"owner": entry, "name": name}
            if skill:
                entry["skills"] = [skill]
        cfg["roles"][key] = entry

    authors = {}
    for key, flow in mapping(draft["flows"], "流程").items():
        steps = dict(mapping(flow, key))
        by = steps.pop("by", None)
        require(
            isinstance(by, list) and by and all(isinstance(x, str) for x in by),
            f"{key} 需在 by 列出拟经办岗位",
        )
        require(len(set(by)) == len(by), f"{key} 经办岗位重复")
        authors[key] = by
        cfg["flows"][key] = steps

    validate_project(cfg)
    names = [name.casefold() for name in cfg["members"].values()]
    require(
        len(names) == len(set(names)),
        "同名成员请先核实是否同一真人，重名时补充区分信息",
    )
    if cfg["mode"] == "multi":
        require(len(cfg["repositories"]) >= 2, "多仓项目请提供协作仓和相关业务仓的映射")
    for key, roles in authors.items():
        for role in roles:
            require(role in cfg["roles"], f"{key} 经办岗位 {role} 未登记")
            task = dict(id=key, role=role, gates=cfg["flows"][key], history=[])
            problems = conflicts(cfg, task)
            require(not problems, f"{role} 经办时，" + "；".join(problems))
    return cfg, authors


def preview(folder, cfg, authors):
    # Bind the preview to the resolved location and every choice, including gate order.
    payload = json.dumps([str(folder), cfg, authors], ensure_ascii=False)
    token = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    print(f"完整协作预览 | {cfg['name']} ({cfg['id']}) | {cfg['mode']}")
    print(f"协作根目录：{folder}")
    for key, repo in cfg["repositories"].items():
        print(f"仓库或模块 {key} → {repo}")
    for member, name in cfg["members"].items():
        assigned = [
            f"{r['name']} ({key})"
            for key, r in cfg["roles"].items()
            if r["owner"] == member
        ]
        print(f"{name} ({member}) | {'、'.join(assigned) or '暂未分岗'}")
    for key, role in cfg["roles"].items():
        if role.get("skills"):
            print(f"{key} 推荐专项 Skill：{', '.join(role['skills'])}")
    for key, flow in cfg["flows"].items():
        chain = [
            f"{STAGES[step]} {role} ({cfg['roles'][role]['owner']})"
            for step, role in flow.items()
        ]
        print(f"{key} | 拟经办 {' / '.join(authors[key])} → " + " → ".join(chain))
        missing = [label for step, label in STAGES.items() if step not in flow]
        if missing:
            print("  本流程未包含：" + "、".join(missing))
    print(
        "启用将在此根目录创建 .ai-team/project.yaml 和空的协作子目录，不导入历史任务。"
    )
    print("仅按登记 ID 核对拟经办与复核分工，未核实本人身份、证据或远端权限。")
    return token


def cli(argv=None):
    parser = argparse.ArgumentParser(description="只读探测、组队预览与按需启用")
    parser.add_argument("--root", type=Path, required=True, help="业务或协作根目录")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("probe", help="只读定位协作目录，不联网")
    actions.add_parser("preview", help="从标准输入接收助手草案，不写入项目")
    actions.add_parser("apply", help="确认后创建配置").add_argument(
        "--confirm", required=True
    )
    args = parser.parse_args(argv)
    try:
        folder, existing = locate(args.root)
        if args.action == "probe":
            if existing:
                print(
                    f"发现项目配置：{existing / 'project.yaml'}，先核对任务来源，再按需 check / board"
                )
            else:
                print(
                    "未发现本地配置。可直接讨论、沿用原工单或请助手预览组队。多仓项目先确认协作仓。"
                )
            return
        require(existing is None, f"已有 {existing}，请沿用现有项目，不要重复初始化")
        require(
            folder != Path(__file__).resolve().parents[1],
            "请选择业务项目，不要在 Skill 根目录初始化",
        )
        draft = json.loads(
            sys.stdin.buffer.read().decode("utf-8-sig"), object_pairs_hook=unique
        )
        cfg, authors = compile_draft(draft)
        token = preview(folder, cfg, authors)
        if args.action == "preview":
            print(f"预览编号 {token} | 未写入项目，待负责人确认")
            return
        require(args.confirm == token, "根目录或方案有变化，请重新预览并确认")
        # Only the write path uses PyYAML, shared with the original init command.
        from team import initialize, read_project

        target = folder / ".ai-team"
        initialize(target, cfg)
        actual, tasks, _ = read_project(target)
        require(actual == cfg and not tasks, "初始化后校验异常，请核对本地记录")
        print("已核对本地配置，当前 0 个任务。未提交、推送或通知成员。")
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f"未完成：{error}\n")


if __name__ == "__main__":
    cli()
