# Contributing

## Skill contract

One directory per skill under `skills/`: `skills/my-skill/SKILL.md`. That is the standard layout discovered by the `skills` CLI and skills.sh; keep it flat unless categories are needed. No per-skill README, no shared code between skills.

Frontmatter:

- `name` — lowercase, hyphenated, at most 64 characters, and identical to the directory name.
- `description` — at most 1024 characters. It states what the skill does **and** when to use it; it is the only text an agent matches on when deciding whether to load the skill. Name the concrete symptoms that should trigger it.

Body sections, in this order:

1. What it is, and why it beats the obvious alternative.
2. How to install and verify it — one command, and the output that means "done".
3. The primary command path, with a done-criterion that is about the result, not the exit code.
4. Branches and failure modes: the cases where the default path is wrong, and what to do instead.
5. Related tools, including which skill owns work that is out of scope here.

Keep each skill self-contained: no imports or links across skills. Put long reference material in a sibling file (`reference.md`, `reference/*.md`) and link it from `SKILL.md`; the body stays short enough to read in one pass.

## Local check

```bash
python3 scripts/validate-skills.py
```

CI runs the same script as the check `validate skills`. It validates frontmatter, name/directory agreement, description length, and that the repository holds at least one skill.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/), scope is the skill name. One skill per commit where practical.

```
feat(my-skill): add skill
docs(liteparse): sharper trigger description
fix(my-skill): correct model pull flag
```

## Pull requests

Branch off `main`; the PR title follows the same convention. CI must pass, and PRs merge by squash.

The main review risk in a skill is an unverified claim: a CLI flag, a version, a model name, an exit message. Say in the PR how you verified it — the command you ran and what it printed — or mark it as inference.

## Issues

Use the issue templates. A bug report needs the host agent and version, the skill name, what you asked the agent to do, and what it did instead. Paste the relevant transcript lines; that is usually the whole diagnosis.
