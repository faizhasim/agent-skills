#!/usr/bin/env python3
"""Validate skills: one top-level directory per skill with a SKILL.md."""

import os
import re
import sys

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKIP_DIRS = {"scripts", "node_modules"}


def parse_frontmatter(path):
    """Return top-level scalar keys of the leading --- block, or None if absent."""
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return None
    if not lines or lines[0].strip() != "---":
        return None
    closes = [index for index, line in enumerate(lines[1:], 1) if line.strip() == "---"]
    if not closes:
        return None
    end = closes[0]
    data, key, block = {}, None, None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if block is not None:
            if raw[:1] in (" ", "\t"):
                block.append(raw.strip())
                continue
            data[key] = " ".join(block)
            key, block = None, None
        if ":" not in raw:
            continue
        name, value = (part.strip() for part in raw.split(":", 1))
        if value in (">", "|", ">-", "|-", ">+", "|+"):
            key, block = name, []
        else:
            data[name] = value.strip("\"'")
    if block is not None:
        data[key] = " ".join(block)
    return data


def check_skill(dir_path):
    """Return a list of error lines for one skill directory."""
    skill = os.path.basename(dir_path)
    skill_md = os.path.join(dir_path, "SKILL.md")
    if not os.path.getsize(skill_md):
        return [f"ERROR {skill}: SKILL.md is empty"]
    data = parse_frontmatter(skill_md)
    if data is None:
        return [f"ERROR {skill}: SKILL.md has no --- frontmatter block"]
    errors = []
    name = data.get("name", "")
    if not name:
        errors.append(f"ERROR {skill}: missing name")
    elif len(name) > 64 or not NAME_RE.match(name):
        errors.append(f"ERROR {skill}: name {name!r} must be 1-64 chars of lowercase words")
    elif name != skill:
        errors.append(f"ERROR {skill}: name {name!r} does not match directory")
    description = " ".join(data.get("description", "").split())
    if not description:
        errors.append(f"ERROR {skill}: missing description")
    elif len(description) > 1024:
        errors.append(f"ERROR {skill}: description is {len(description)} chars (max 1024)")
    return errors


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    errors = []
    checked = 0
    for entry in sorted(os.listdir(root)):
        path = os.path.join(root, entry)
        if os.path.isfile(path):
            if entry.lower() == "skill.md" and entry != "SKILL.md":
                errors.append((entry, f"ERROR {entry}: filename must be SKILL.md"))
            continue
        if entry.startswith(".") or entry in SKIP_DIRS:
            continue
        if os.path.isfile(os.path.join(path, "SKILL.md")):
            checked += 1
            errors.extend((entry, line) for line in check_skill(path))
    if not checked:
        errors.append((".", "ERROR .: no skills found (no top-level directory has SKILL.md)"))
    for _, line in sorted(errors, key=lambda item: item[0]):
        print(line, file=sys.stderr)
    print(f"checked {checked} skill(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
