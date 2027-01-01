"""Local project reports with explicit evidence and reporting windows."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone, date

from assurance import assigned, overlap
from workflow import LABELS, STAGES, conflicts, ACTIONS


def overview(cfg, tasks, states, args):
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if args.period == "week":
        start -= timedelta(days=start.weekday())
    window = "全历史" if args.period == "all" else start.date().isoformat() + " 起 UTC"
    keys = sorted(
        k
        for k, t in tasks.items()
        if not args.iteration or args.iteration == t["iteration"]
    )
    print(
        f"{cfg['name']} / {args.iteration or '全部迭代'} / 本地快照 / 事件范围 {window}"
    )
    counts = Counter(states[k]["step"] for k in keys)
    print(
        f"任务 {len(keys)} 项 ｜ 完成 {counts['done']} ｜ 取消 {counts['cancelled']} ｜ 未结 {len(keys) - counts['done'] - counts['cancelled']}"
    )
    load = defaultdict(Counter)
    roles = Counter()
    blockers = defaultdict(set)
    issues = []
    next_steps = []
    entries = []
    paths = []
    selected = set(keys)
    for k, t in tasks.items():
        s = states[k]
        if s["step"] not in ("done", "cancelled"):
            for loc in t.get("plan", {}).get("scope", []):
                repo, path = loc.split(":", 1)
                for other, r, p in paths:
                    if (
                        other != k
                        and (k in selected or other in selected)
                        and repo == r
                        and overlap(p, path)
                    ):
                        issues.append(
                            f"修改范围重叠 {other} / {k} ｜ {repo}:{p} ↔ {path}"
                        )
                paths.append((k, repo, path))
    for k in keys:
        t, s = tasks[k], states[k]
        for h in t.get("handoffs", []):
            when = datetime.fromisoformat(h["at"]).astimezone(timezone.utc)
            if args.period == "all" or start <= when <= now:
                entries.append(f"{when.isoformat()} {k} 接手 {h['from']} → {h['to']}")
        for e in t["history"]:
            when = datetime.fromisoformat(e["at"]).astimezone(timezone.utc)
            if args.period == "all" or start <= when <= now:
                entries.append(
                    f"{when.isoformat()} {k} {e['by']} {ACTIONS[e['action']]} {e.get('ref', '')} {e.get('result', '')}".rstrip()
                )
        step = s["step"]
        if step in ("done", "cancelled"):
            continue
        issues.extend(conflicts(cfg, t))
        due = t.get("plan", {}).get("due")
        if due and date.fromisoformat(due) < now.date():
            issues.append(f"{k} 已过截止日 {due}")
        if s["transfer"]:
            issues.append(
                f"{k} 待接手 {assigned(t)} → {cfg['roles'][t['role']]['owner']}"
            )
        if s["changes"] and not any("reuse" in e for e in t["history"]):
            issues.append(f"{k} 跨版复用待确认")
        if t["history"] and t["history"][-1].get("result") == "return":
            issues.append(f"{k} 已退回，需新版本")
        for dep in s["waiting"]:
            blockers[dep].add(k)
        role = s["role"]
        who = s["actor"] or "冲突"
        if s["transfer"]:
            role = t["role"]
            who = cfg["roles"][role]["owner"]
        roles[role] += 1
        bucket = (
            "等待"
            if s["waiting"]
            else ("待审验" if step in STAGES and step != "deploy" else "待办")
        )
        load[who]["待办" if s["transfer"] else bucket] += 1
        desc = "等待 " + ",".join(s["waiting"]) if s["waiting"] else LABELS[step]
        if s["transfer"]:
            desc = "先确认接手"
        next_steps.append(f"{k} {t['iteration']} ｜ {role} / {who} ｜ {desc}")
    print("期间事件（按 UTC 排序）")
    print("\n".join(sorted(entries, key=lambda entry: entry.split(" ", 1)[0])) or "无")
    print("当前负载（按下一步计数，不等于工时）")
    for member, c in sorted(load.items()):
        print(f"{member} 待办 {c['待办']} / 待审验 {c['待审验']} / 等待 {c['等待']}")
    print("当前岗位：" + "，".join(f"{r} {n}" for r, n in roles.items()))
    for k, children in sorted(blockers.items(), key=lambda x: -len(x[1])):
        issues.append(
            f"{k}（{LABELS[states[k]['step']]}）阻塞 {len(children)} 项："
            + ", ".join(sorted(children))
        )
    print("待核对风险（只比较已登记范围、截止日与依赖）")
    print("\n".join(dict.fromkeys(issues)) or "未发现已登记风险")
    print("下一步")
    print("\n".join(next_steps) or "无未结任务")
