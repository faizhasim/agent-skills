---
name: tern-demo-video
description: Record a polished Nord-themed terminal demo video with Tern for sharing in Slack, Confluence, or MkDocs. Use ONLY when the user explicitly asks for a Tern terminal demo capture, e.g. invokes `/tern-demo-video` or says "record a terminal demo video with Tern". Opens a dedicated Tern capture window, lets the human record a live session, then renders a flat 16:9 H.264 MP4 (1920x1080 or 1280x720) with poster, contact sheet, and embed snippets. Do not trigger for ordinary terminal work or without an explicit human request.
compatibility: Requires Tern desktop 1.0.6+ (session-record, session-replay, film), ffmpeg/ffprobe, and Python 3 on PATH in a desktop session. No network needed.
---

# Tern demo video

Record a live terminal walkthrough in its own Tern window and turn it into a
clean, full-frame Nord-dark video for Slack, Confluence, or MkDocs. It uses
Tern's native session recording and film renderer instead of a fuzzy OS screen
recording, and it runs in an isolated Tern config/daemon so your agent pane,
other tabs, and other sessions never appear in the capture. Output is always
16:9: 1920×1080 by default, or compact 1280×720. The capture is interactive:
the human does the work in the capture window while the agent waits.

## Install and verify

Run from the skill root:

```bash
python3 scripts/tern-demo.py check
```

Done when it prints JSON with `"ok": true`, a Tern version `1.0.6` or newer,
`"session_record": true`, `"session_replay": true`, `"film": true`,
`"ffmpeg": "<ffmpeg path>"`, and `"nord_asset": true`. It needs Tern desktop
with a GUI session, `ffmpeg` + `ffprobe`, and Python 3; no install step and no
network. If anything is missing, stop and report it — do not fall back to
screen capture or another tool.

## Capture a demo

This skill is human-in-the-loop and explicit-invocation only: never start a
capture unless the user asked for one. Use your harness's question tool for
both checkpoints below (omp/opencode: `ask`; Claude Code:
`AskUserQuestion`; another harness: its equivalent). If no question tool is
available, ask in prose and wait for a reply. Do not start recording until the
first question is answered.

1. **Ask for the capture settings.** Ask with defaults the user can accept:
   - `name` — demo folder and file stem (default `terminal-demo`).
   - `out` — output root folder (default `./demos`).
   - `size` — `1920x1080` (16:9, recommended for Slack, Confluence, MkDocs) or
     `1280x720` (16:9 compact).
   - `cwd` — directory the demo shell starts in (default the current working
     directory).

   Treat a cancelled question as: do nothing.

2. **Start the capture window.** Use the answers:

   ```bash
   python3 scripts/tern-demo.py start \
     --name "<name>" --out "<out>" --cwd "<cwd>" --size 1920x1080 --json
   ```

   Done when JSON has `"ok": true` and `"recording": true`. Keep its
   `state_file` path for the next steps. The script opens a dedicated Tern
   window named after `name` (bundled Nord dark theme), clears its shell, and
   starts `session-record` in that window only. Do not reuse or edit the user's
   own Tern window.

3. **Ask the user to perform the demo.** Call the question tool again and
   include the exact instruction:

   > Recording is live in the dedicated Tern window **“<name>”**. Switch to
   > that window and do your demo. When finished, switch back to this agent
   > window and submit **Done — stop & render**.

   Offer: **Done — stop & render** (default) and **Cancel and discard**. While
   the question is open, do nothing else. The user returning to this agent is
   the stop signal.

4. **Stop and render.**
   - On **Done — stop & render**:

     ```bash
     python3 scripts/tern-demo.py finish --state "<state_file>" --json
     ```

   - On **Cancel and discard** (or a cancelled question):

     ```bash
     python3 scripts/tern-demo.py cancel --state "<state_file>" --json
     ```

   Done for finish when JSON has `"ok": true` and the returned `video` and
   `poster` paths exist and are non-empty, with `"width"`/`"height"` equal to
   the chosen 16:9 size. The script stops the recording, closes the capture
   window, renders a flat neutral-camera Nord video, trims the idle lead-in
   before the first keystroke, writes `<name>.mp4`, `<name>.poster.png`,
   `<name>.sheet.png`, and `embed.md`, and deletes the temporary recording.

5. **Report the result.** Give the user the absolute paths for the video,
   poster, contact sheet, and `embed.md`, plus resolution, duration, and file
   size. Mention that `embed.md` has ready snippets for MkDocs/Markdown,
   Confluence, and Slack. Remind them to review the clip for sensitive text
   before sharing — the skill only writes local files and never uploads.

## Branches and failure modes

- **Check fails, old Tern, or no display.** Stop and report what is missing. A
  Tern window cannot open over SSH/headless; do not substitute an OS
  screen-recorder.
- **Another capture is active.** `start` refuses and names its state file;
  finish or cancel that capture first. One capture runs at a time.
- **Question tool unavailable.** Ask in prose and wait for an explicit answer.
  Never infer "done" or auto-stop after a timeout.
- **Capture window closed mid-recording.** `finish` reports a missing
  recording and keeps its work directory and logs. Report that path, then run
  `cancel` with the same state file to clean up; do not record the user's own
  window as a fallback.
- **Theme warning.** The script bundles its own Nord CSS (`assets/nord.css`)
  and also copies the user's Tern settings/themes. If a theme call warns, keep
  going and check that the rendered video is Nord; do not switch the user's
  terminal theme during capture.
- **Privacy.** The window uses an isolated Tern config and daemon, so no other
  tabs, sessions, or agent chat are captured. The terminal's own text and
  scrollback still are; review before sharing. Only use this skill on the
  user's explicit request.

## Related tools

Tern's pane **Record pane** / `record_pane` uploads a clip to live.omp.sh and
is out of scope here; so is OS-level screen recording. Tern internals are
documented by `tern docs scripts/harness`, `tern help dev`, and
`tern film --help`. No other skill in this repository owns terminal demo
capture.
