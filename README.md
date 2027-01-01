# agent-skills

Personal agent skills for [the `skills` CLI](https://github.com/vercel-labs/skills) (`pnpm dlx skills add`), consumed by OpenCode/OMP on my machines.

## Install

```bash
pnpm dlx skills add faizhasim/agent-skills --skill liteparse -g -y --agent opencode
```

Each skill is installed by name, so repeat the command with a different `--skill` for each one.
`skills/` is the standard discovery directory for the `skills` CLI and [skills.sh](https://skills.sh), so the same path works whether you install by name or browse the repository.

`setup-post-nix.sh skills` installs whatever `scripts/agent-skills.tsv` declares.

## Skills

| Skill | What it covers |
|---|---|
| `liteparse` | Local OCR and layout-aware parsing with the `lit` (LiteParse) CLI and its OCRia-nano-1 model. Trigger it when a PDF or image has no text layer (scans, photos, faxes, receipts, certificates), when Tesseract output is garbled, when tables or reading order must be recovered from image-only pages, or when a password-protected PDF must be parsed. |
| `tern-demo-video` | Explicit human-in-the-loop terminal demo capture with the `tern` CLI: opens an isolated Nord-themed Tern window, records the user's live demo, then renders a flat 16:9 MP4 for Slack/Confluence/MkDocs plus poster, contact sheet, and embed snippets. |

## Repository layout

```
skills/<skill>/SKILL.md       one directory per skill, under `skills/`
scripts/validate-skills.py    frontmatter and layout check
.github/workflows/validate.yml
.github/ISSUE_TEMPLATE/      skill request and skill bug forms
CONTRIBUTING.md               the skill contract and review process
LICENSE
```

## Adding a skill

Create `skills/my-skill/SKILL.md`; the directory name must equal the frontmatter `name`.
`name` is lowercase and hyphenated, `description` is the trigger text — what the skill does and when to use it.
Run `python3 scripts/validate-skills.py` before you push.
The full contract, commit convention and review expectations are in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
