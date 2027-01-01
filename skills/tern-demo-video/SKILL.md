---
name: tern-demo-video
description: Record a polished Nord-themed terminal demo as an animated WebP (default), MP4 video, and/or animated GIF with Tern for sharing in Slack, Confluence, or MkDocs. Use ONLY when the user explicitly asks for a Tern terminal demo capture, e.g. invokes `/tern-demo-video` or says "record a terminal demo video with Tern". Opens a dedicated Tern capture window, lets the human record a live session, then renders a flat 16:9 H.264 MP4 (1920x1080 or 1280x720) and/or animated WebP/GIF (capped at 1280 px wide, 15 fps) with poster, contact sheet, and embed snippets. Do not trigger for ordinary terminal work or without an explicit human request.
compatibility: Requires Tern desktop 1.0.6+ (session-record, session-replay, film), ffmpeg/ffprobe (ffmpeg built with `libwebp_anim` for default WebP), and Python 3 on PATH in a desktop session. No network needed.
---

# Tern demo video

Record a live terminal walkthrough in its own Tern window and render a clean,
full-frame Nord-dark animated WebP (default), MP4 video, and/or animated GIF
for Slack, Confluence, or MkDocs. WebP and GIF are capped at 1280 px wide at
15 fps (both supported capture sizes yield 1280×720); MP4 is 16:9 and keeps
the chosen size (1920×1080 or 1280×720). Uses Tern's native session recording
and film renderer in an isolated config/daemon, so other tabs, sessions, and
agent chat never appear in the capture. Tern has no native WebP, GIF, or
asciicast export: WebP and GIF images are derived from the trimmed film render
with ffmpeg. The capture is interactive: the human demos in the capture window
while the agent waits.

## Install and verify

Run from the skill root:

```bash
python3 scripts/tern-demo.py check
```

Done when JSON prints `"ok": true`, Tern `1.0.6` or newer,
`"session_record": true`, `"session_replay": true`, `"film": true`, an
`ffmpeg` path, `"webp_encoder": true`, and `"nord_asset": true`. Missing
anything (or no GUI display, e.g. over SSH): stop and report it; do not fall
back to OS screen capture.

## Capture a demo

Explicit-invocation only: never start a capture unless the user asked for one.
Use your harness's question tool for both checkpoints (omp/opencode: `ask`;
Claude Code: `AskUserQuestion`; another harness: its equivalent; none: ask in
prose and wait). Do not start recording until the first question is answered.

1. **Ask for the capture settings.** Ask with defaults the user can accept:
   - `name` — demo folder and file stem (default `terminal-demo`).
   - `out` — output root folder (default `./demos`).
   - `size` — `1920x1080` (recommended for Slack, Confluence, MkDocs) or
     `1280x720`.
   - `format` — `webp` (default), `mp4`, `gif`, `all`, or comma-separated
     combinations e.g. `webp,mp4`. WebP and GIF are capped at 1280 px wide
     and 15 fps, so both supported capture sizes yield a 1280×720 animated
     image; MP4 keeps the chosen capture size.
   - `cwd` — directory the demo shell starts in (default the current working
     directory).

   A cancelled question means: do nothing.

2. **Start the capture window.**

   ```bash
   python3 scripts/tern-demo.py start \
     --name "<name>" --out "<out>" --cwd "<cwd>" --size "<size>" \
     --format "<format>" --json
   ```

   Done when JSON has `"ok": true` and `"recording": true`; keep its
   `state_file` path. `start` opens a dedicated Tern window named after `name`
   at exactly the chosen size and records only that window; it fails instead of
   recording at another size. The window must stay at its size (no maximize,
   fullscreen, or drag-resize) — Tern replays at the recorded viewport. Never
   reuse or edit the user's own Tern window.

3. **Ask the user to perform the demo.** Call the question tool again and
   include the exact instruction:

   > Recording is live in the dedicated Tern window **“<name>”**. Switch to
   > that window and do your demo. When finished, switch back to this agent
   > window and submit **Done — stop & render**.

   Offer: **Done — stop & render** (default) and **Cancel and discard**. While
   the question is open, do nothing else. The user returning to this agent is
   the stop signal. When a tiling window manager is running, also tell the
   user the capture window is floating and must stay at its size.

4. **Stop and render.**
   - On **Done — stop & render**:

     ```bash
     python3 scripts/tern-demo.py finish --state "<state_file>" --json
     ```

   - On **Cancel and discard** (or a cancelled question):

     ```bash
     python3 scripts/tern-demo.py cancel --state "<state_file>" --json
     ```

   Done for finish when JSON has `"ok": true`, `formats` contains the chosen
   formats, and each produced media path exists and is non-empty (`webp`
   path for `webp`, `video` for `mp4`, `gif` for `gif`). `width`/`height`
   equal the chosen capture size for MP4; `webp_width`/`webp_height` and
   `gif_width`/`gif_height` report the actual animated-image dimensions
   (1280x720 for supported sizes). `finish` closes the capture window, writes
   `<name>.webp`, `<name>.mp4`, and/or `<name>.gif` as selected,
   `<name>.poster.png`, `<name>.sheet.png`, and `embed.md`, and deletes the
   temporary recording.

5. **Report the result.** Give the user the absolute paths for each produced
   media file (WebP, MP4, and/or GIF), poster, contact sheet, and `embed.md`,
   plus resolution, duration, and file size(s). Mention that `embed.md` has
   ready format-specific snippets for MkDocs/Markdown, Confluence, and Slack
   covering only the produced format(s). Remind them to review the clip for
   sensitive text before sharing — the skill only writes local files and never
   uploads.

## Branches and failure modes

- **Another capture is active.** `start` refuses and names its state file;
  finish or cancel that capture first. One capture runs at a time.
- **Capture window cannot be sized** (a tiling window manager other than
  AeroSpace, or a size larger than the display). `start` reports the observed
  viewport. Float the capture window in the window manager, or pick
  `1280x720`, then start again; do not record at another size and resize
  afterwards. AeroSpace is floated per window by the script — do not pause
  AeroSpace globally or edit the user's AeroSpace config.
- **Question tool unavailable.** Ask in prose and wait for an explicit answer.
  Never infer "done" or auto-stop after a timeout.
- **Capture window closed mid-recording.** `finish` reports a missing
  recording and keeps its work directory and logs. Report that path, then run
  `cancel` with the same state file.
- **Theme warning.** Keep going and check the rendered media is Nord; never
  switch the user's terminal theme during capture.
- **Missing WebP encoder.** `check` reports `"webp_encoder": false`, and
  `start` fails before recording when WebP is requested. Use an ffmpeg build
  with `libwebp_anim`, or capture with `--format mp4` or `--format gif`.
- **Privacy.** The isolated config and daemon exclude other tabs, sessions,
  and agent chat; the terminal's own text and scrollback are still captured.
  Review before sharing.

Out of scope: asciicast/`.cast` capture — Tern's `session-record` writes its
own replay format consumed by `tern film`, which renders MP4/PNG only, and
WebP/GIF are derived by ffmpeg conversion (Tern has no native WebP/GIF
export); Tern's pane **Record pane** / `record_pane` (uploads to live.omp.sh)
and OS-level screen recording. Tern internals: `tern docs scripts/harness`,
`tern help dev`, and `tern film --help`.
