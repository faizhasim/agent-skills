# Security

Skills in this repository are instructions that an agent loads and follows. They are
not sandboxed: a malicious or careless skill can tell an agent to run commands, read
files, or send data anywhere. Treat a change to a `SKILL.md` as a change to code that
runs with your credentials.

## Report a vulnerability

Use GitHub's private reporting on this repository:
**Security → Report a vulnerability** (also linked from the Security tab).

In scope:

- instructions that exfiltrate credentials, keys, or document contents
- commands that write outside the paths a skill claims to touch
- install steps that fetch unpinned or unverified artifacts
- trigger text (`description`) that hijacks unrelated tasks

Out of scope: bugs in the tools a skill documents (report those upstream), and the
behaviour of an agent that ignores a skill's instructions.

There is no bounty and no response-time commitment. Fixes land as normal commits, and
the report stays private until a fix ships.
