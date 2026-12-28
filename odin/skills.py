"""ODIN Day 4 — skills: discover SKILL.md files and build their prompt catalog.

Concept: skills are data folders under workdir/skills/<name>/SKILL.md; the
catalog advertises them and `read_skill` loads the chosen file on demand.

Design rules:
- Only a leading front matter block supplies the short description.
- Skill loading uses exact catalog names, never caller-built filesystem paths.
- Missing skills return an ERROR string listing what is actually available.
"""

import os

SKILLS_DIR = "skills"
_CATALOG_HEADER = "Skills available (load one with the use_skill tool when relevant):"


def _description(path: str) -> str:
    """Return the front matter `description:` value, or "" when absent."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return ""
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        key, sep, value = stripped.partition(":")
        if sep and key.strip().lower() == "description":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value
    return ""


def catalog(workdir: str) -> dict[str, dict]:
    """Return {name: {"description", "path"}} for every valid skill folder."""
    root = os.path.join(os.fspath(workdir), SKILLS_DIR)
    if not os.path.isdir(root):
        return {}
    skills: dict[str, dict] = {}
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name, "SKILL.md")
        if os.path.isfile(path):
            skills[name] = {"description": _description(path), "path": path}
    return skills


def catalog_prompt(workdir: str) -> str:
    """Return the skills catalog section, or an empty string when none exist."""
    skills = catalog(workdir)
    if not skills:
        return ""
    lines = [_CATALOG_HEADER]
    lines.extend(f"- {name}: {info['description']}" for name, info in skills.items())
    return "\n".join(lines)


def read_skill(workdir: str, name: str) -> str:
    """Return the full SKILL.md text, or an ERROR listing available skills."""
    skills = catalog(workdir)
    info = skills.get(name)
    if info is None:
        available = ", ".join(skills) or "none"
        return f"ERROR: no skill named {name}. Available: {available}"
    with open(info["path"], encoding="utf-8", errors="replace") as handle:
        return handle.read()
