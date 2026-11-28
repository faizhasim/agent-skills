# agent-skills

Personal agent skills for [the `skills` CLI](https://github.com/vercel-labs/skills) (`pnpm dlx skills add`), consumed by OpenCode/OMP on my machines.

## Skills

| Skill | What it covers |
|---|---|
| `liteparse` | Local OCR + layout-aware parsing with LiteParse (`lit`) and the OCRia-nano-1 model: install, model pull, CLI usage, scanned-PDF failure modes |

## Install

```bash
pnpm dlx skills add faizhasim/agent-skills --skill liteparse -g -y --agent opencode
```

`setup-post-nix.sh skills` installs whatever `scripts/agent-skills.tsv` declares.

## Add a skill

One directory per skill at the repository root, with a `SKILL.md` carrying `name` and `description` frontmatter:

```
<skill-name>/SKILL.md
```

Keep each skill self-contained (no imports from other skills). The `description` is the trigger text — say what the skill does and when to use it.
