"""Check repository assistant files offline. Requires PyYAML from requirements-dev.txt."""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ENTRY_POINTS = ("AGENTS.md", "CLAUDE.md", ".antigravityrules")
AGENTS_ONLY = {"production-gate", "task-kickoff"}
CLAUDE_ONLY = {"ci-status", "git-sync", "release-check", "spec"}


def check(root: Path) -> list[str]:
    errors = []
    files = [root / name for name in ENTRY_POINTS]
    for folder in (".agents", ".claude", ".gemini"):
        files.extend((root / folder).rglob("*.md"))
        for path in (root / folder).rglob("*.py"):
            try:
                compile(path.read_bytes(), str(path), "exec")
            except SyntaxError as exc:
                errors.append(f"{path.relative_to(root)}:{exc.lineno} {exc.msg}")

    for path in files:
        rel = path.relative_to(root)
        if not path.is_file():
            errors.append(f"Missing {rel}")
            continue
        text = path.read_text(encoding="utf-8-sig")
        targets = re.findall(r"\]\(([^)]+)\)", text)
        if path.name == "CLAUDE.md":
            targets.extend(re.findall(r"^@(\S+)", text, re.MULTILINE))
        for target in targets:
            if target.startswith(("https://", "http://", "#", "mailto:")):
                continue
            dest = (path.parent / target.split("#")[0]).resolve()
            if not dest.is_relative_to(root) or not dest.exists():
                errors.append(f"{rel}: invalid local reference {target}")
        if len(re.findall(r"^ *```", text, re.MULTILINE)) % 2:
            errors.append(f"{rel}: unclosed code fence")
        skill = path.name == "SKILL.md"
        agent = path.parent == root / ".claude/agents"
        if not text.startswith("---\n"):
            if skill or agent:
                errors.append(f"{rel}: missing frontmatter")
            continue
        header, sep, _ = text[4:].partition("\n---\n")
        try:
            data = yaml.safe_load(header) if sep else None
        except yaml.YAMLError as exc:
            errors.append(f"{rel}: invalid frontmatter at {exc.problem_mark}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{rel}: expected YAML mapping")
            continue
        if skill or agent:
            name = path.parent.name if skill else path.stem
            if data.get("name") != name or not isinstance(data.get("description"), str) or not data["description"].strip():
                errors.append(f"{rel}: check name and description")
        if skill and rel.parts[0] == ".agents":
            extra = data.keys() - {"name", "description", "metadata", "license", "allowed-tools"}
            if extra:
                errors.append(f"{rel}: unsupported skill keys {sorted(extra)}")

    agents, claude = (
        {p.parent.name: p for p in (root / folder / "skills").glob("*/SKILL.md")}
        for folder in (".agents", ".claude")
    )
    if agents.keys() - claude.keys() != AGENTS_ONLY or claude.keys() - agents.keys() != CLAUDE_ONLY:
        errors.append("Check missing skill copies and client-specific skill lists")
    index = (root / "AGENTS.md").read_text(encoding="utf-8") if (root / "AGENTS.md").exists() else ""
    skills_section = index.partition("## Skills\n")[2].partition("\n## ")[0]
    documented = set(re.findall(r"`([a-z][a-z0-9-]*)`", skills_section))
    for name in documented ^ (agents.keys() | claude.keys()):
        errors.append(f"Skill inventory mismatch in AGENTS.md: {name}")
    for name in agents.keys() & claude.keys():
        if agents[name].read_text(encoding="utf-8") != claude[name].read_text(encoding="utf-8"):
            errors.append(f"Skill copies differ: {name}")

    settings = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8-sig"))
    if not (root / ".claude/agents" / f"{settings['agent']}.md").is_file():
        errors.append("Missing configured lead agent")
    hooks = set()
    for groups in settings["hooks"].values():
        for group in groups:
            for hook in group["hooks"]:
                match = re.search(r'\$CLAUDE_PROJECT_DIR/(\.claude/hooks/[\w.-]+\.py)', hook["command"])
                if not match or not (root / match[1]).is_file():
                    errors.append("Invalid hook command or missing hook script")
                else:
                    hooks.add(match[1])
    for path in (root / ".claude/hooks").glob("*.py"):
        if path.relative_to(root).as_posix() not in hooks:
            errors.append(f"Unregistered hook: {path.name}")
    return errors


if __name__ == "__main__":
    try:
        issues = check(ROOT)
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"FAIL: {error}")
    if issues:
        sys.exit("\n".join(f"FAIL: {issue}" for issue in issues))
    print("PASS: assistant references, metadata, skill mirrors, hook configuration and Python syntax")
