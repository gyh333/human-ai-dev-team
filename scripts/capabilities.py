"""Discover candidate specialist skills without importing or running their content."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from workflow import skill_id, require


def detect(root):
    def read(name):
        p = root / name
        if p.is_file() and p.resolve().is_relative_to(root):
            with p.open(encoding="utf-8-sig") as src:
                return src.read(512000)
        return ""

    hits = []
    build = " ".join(read(k) for k in ("pom.xml", "build.gradle", "build.gradle.kts"))
    if "org.springframework.boot" in build:
        hits.append("java-springboot")
    if "mysql" in build.lower():
        hits.append("mysql")
    if re.search(r"(?m)^\s*sdk:\s*flutter\b", read("pubspec.yaml")):
        hits.append("flutter-expert")
    if read("tsconfig.json"):
        hits.append("typescript-pro")
    pkg = json.loads(read("package.json") or "{}")
    require(isinstance(pkg, dict), "核对 package.json 对象")
    deps = set()
    for k in ["dependencies", "devDependencies", "peerDependencies"]:
        require(isinstance(pkg.get(k, {}), dict), f"核对 package.json 的 {k}")
        deps.update(pkg.get(k, {}))
    for names, skill in [
        ({"react", "next"}, "vercel-react-best-practices"),
        ({"vue", "nuxt"}, "vue-best-practices"),
        ({"typescript"}, "typescript-pro"),
        ({"express", "fastify", "@nestjs/core"}, "nodejs-backend-patterns"),
        ({"@playwright/test", "playwright"}, "playwright-expert"),
        ({"mysql", "mysql2"}, "mysql"),
    ]:
        if names & deps:
            hits.append(skill)
    return list(dict.fromkeys(hits))


def inspect(folders, name):
    found = {}
    for base in folders:
        f = base / skill_id(name) / "SKILL.md"
        try:
            if not f.is_file():
                continue
            key = f.resolve(strict=True)
            raw = key.read_bytes()
            front = re.split(r"(?m)^---[ \t]*\r?$", raw.decode("utf-8-sig"), maxsplit=2)
            labels = (
                re.findall(r"(?m)^name:[ \t]*([^\r\n]+)", front[1])
                if len(front) == 3 and not front[0].strip()
                else []
            )
            if len(labels) != 1 or labels[0].strip().strip("'\"") != name:
                print(f"{name} 元数据待人工核对 {key}")
                continue
            found[key] = sha256(raw).hexdigest()[:16]
        except (OSError, UnicodeError, RuntimeError):
            print(f"{name} 无法读取 {f}")
    return found


def main():
    p = argparse.ArgumentParser(
        description="只读检查指定模块和 Skill 入口，不安装、不联网"
    )
    p.add_argument("--root", type=Path, required=True)
    p.add_argument(
        "--dir", action="append", type=Path, dest="dirs", help="只检查指定目录，可重复"
    )
    p.add_argument(
        "--project", type=Path, help="可选的协作根目录，按 --role 读取项目推荐项"
    )
    p.add_argument("--role")
    p.add_argument("names", nargs="*")
    a = p.parse_args()
    try:
        root = a.root.resolve(strict=True)
        require(root.is_dir(), "请选择业务模块目录")
        require(bool(a.role) == bool(a.project), "--role 和 --project 一起使用")
        roles = []
        if a.project:
            from team import load
            from workflow import validate_project

            cfg = load(a.project / ".ai-team/project.yaml")
            validate_project(cfg)
            require(a.role in cfg["roles"], "岗位未登记")
            roles = cfg["roles"][a.role].get("skills", [])
        stack = detect(root)
        home = Path.home()
        folders = a.dirs or [
            root / ".agents/skills",
            home / ".agents/skills",
            home / ".claude/skills",
            Path(os.getenv("CODEX_HOME") or home / ".codex") / "skills",
        ]
        print(
            "岗位推荐："
            + (", ".join(roles) or "未指定")
            + " ｜ 模块候选："
            + (", ".join(stack) or "未识别，请结合实际入口判断")
        )
        for name in dict.fromkeys(roles + a.names + stack):
            found = inspect(folders, name)
            print(
                name,
                "未找到，按项目规范执行"
                if not found
                else "同名多份，需选择"
                if len(found) > 1
                else "找到入口",
            )
            for path, digest in found.items():
                print(f"  {digest} {path}")
        print("指纹仅覆盖 SKILL.md。发现文件不代表已加载，须核对宿主与实际使用回报。")
    except (ValueError, OSError, RuntimeError) as e:
        p.exit(1, f"未完成：{e}\n")


if __name__ == "__main__":
    main()
