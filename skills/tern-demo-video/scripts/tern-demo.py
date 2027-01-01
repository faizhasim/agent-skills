#!/usr/bin/env python3
"""Capture a Nord-themed Tern terminal demo and render sharing-ready artefacts.

Subcommands:
    check                         verify tern / ffmpeg / needed Tern verbs
    start --name NAME ...         open an isolated Tern window and start recording
    finish --state FILE           stop, render WebP (default) / MP4 / GIF + poster + contact sheet + embed.md
    cancel --state FILE           stop and discard an in-progress capture
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
NORD_ASSET = SKILL_ROOT / "assets" / "nord.css"
THEME_NAME = "stylix-nord"
SIZES = {"1920x1080": (1920, 1080), "1280x720": (1280, 720)}
FPS = 30
MEDIA_FORMATS = ("webp", "mp4", "gif")
DEFAULT_FORMAT = "webp"
ANIMATED_FPS = 15
ANIMATED_MAX_WIDTH = 1280


def parse_formats(value) -> list[str]:
    """Normalize a format string/list into canonical MEDIA_FORMATS order."""
    if isinstance(value, str):
        raw = value.split(",")
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raise RuntimeError(
            f"unsupported format value {value!r}; expected webp, mp4, gif, all, or a comma-separated list"
        )
    tokens = [str(token).strip().lower() for token in raw]
    if not tokens or any(not token for token in tokens):
        raise RuntimeError(
            f"empty output format in {value!r}; expected webp, mp4, gif, all, or a comma-separated list"
        )
    requested: set[str] = set()
    for token in tokens:
        if token == "all":
            requested.update(MEDIA_FORMATS)
        elif token in MEDIA_FORMATS:
            requested.add(token)
        else:
            raise RuntimeError(
                f"unknown output format {token!r}; expected webp, mp4, gif, all, or a comma-separated list"
            )
    return [fmt for fmt in MEDIA_FORMATS if fmt in requested]


def ffmpeg_has_webp_anim(ffmpeg: str) -> bool:
    try:
        proc = run([ffmpeg, "-hide_banner", "-encoders"], check=False, timeout=30)
    except Exception:
        return False
    output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    return bool(re.search(r"\blibwebp_anim\b", output))


def eprint(*args):
    print(*args, file=sys.stderr)


def find_tern() -> str:
    tern = shutil.which("tern")
    if tern:
        return tern
    mac = Path("/Applications/Tern.app/Contents/MacOS/tern")
    if mac.exists():
        return str(mac)
    raise RuntimeError("tern CLI not found on PATH (install Tern desktop, 1.0.6+)")


def find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    return ffmpeg


def user_config_dir() -> Path:
    if os.environ.get("TERN_CONFIG_DIR"):
        return Path(os.environ["TERN_CONFIG_DIR"]).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Tern"
    for candidate in (
        Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "tern",
        Path.home() / ".local" / "share" / "tern",
    ):
        if candidate.exists():
            return candidate
    return Path.home() / ".config" / "tern"


def state_root() -> Path:
    if os.environ.get("TERN_DEMO_STATE_DIR"):
        return Path(os.environ["TERN_DEMO_STATE_DIR"]).expanduser()
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "tern-demo-video"


def current_state_path() -> Path:
    return state_root() / "current.json"


def run(cmd, *, env=None, timeout=120, check=True, text=True):
    proc = subprocess.run(
        [str(c) for c in cmd],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"{cmd[0]} failed ({proc.returncode}): {detail}")
    return proc


def ctl(ep: str | Path, line: str, *, timeout: int = 30):
    """Send one raw ctl line; return its JSON reply."""
    tern = find_tern()
    try:
        proc = subprocess.run(
            [tern, "ctl", "--control", str(ep), line],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"tern ctl timed out ({line})") from exc
    out = (proc.stdout or "").strip()
    data = None
    if out:
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            for row in reversed(out.splitlines()):
                row = row.strip()
                if row.startswith("{"):
                    try:
                        data = json.loads(row)
                        break
                    except json.JSONDecodeError:
                        pass
    if data is None:
        err = (proc.stderr or "").strip()
        raise RuntimeError(f"tern ctl {line!r} returned no JSON: {err or out}")
    return data


def wait_for_state(ep: Path, deadline: float = 20.0):
    start = time.monotonic()
    last_err = None
    while time.monotonic() - start < deadline:
        try:
            state = ctl(ep, "state", timeout=5)
            if state.get("ok"):
                return state
        except Exception as exc:  # socket not up yet
            last_err = exc
        time.sleep(0.2)
    raise RuntimeError(f"Tern window did not become ready on {ep}: {last_err}")


def wait_for_prompt(ep: Path, deadline: float = 10.0):
    start = time.monotonic()
    while time.monotonic() - start < deadline:
        state = ctl(ep, "state", timeout=5)
        focused = state.get("focused") or {}
        if focused.get("prompt"):
            return True
        time.sleep(0.2)
    return False


def seed_config(work: Path) -> Path:
    """Copy the user's Tern settings/themes, add Nord, and return config dir."""
    config = work / "config"
    themes = config / "themes"
    themes.mkdir(parents=True, exist_ok=True)
    source = user_config_dir()
    settings: dict = {}
    src_settings = source / "settings.json"
    if src_settings.exists():
        try:
            settings = json.loads(src_settings.read_text(encoding="utf-8"))
        except Exception:
            settings = {}
    src_themes = source / "themes"
    if src_themes.is_dir():
        try:
            shutil.copytree(src_themes, themes, dirs_exist_ok=True)
        except Exception:
            pass
    # Match the user's terminal: keep their dark theme when they set one, and
    # bundle Nord only when they have none. For the house Nord theme, use the
    # bundled palette (kept in sync with the user's stylix/WezTerm Nord) instead
    # of the possibly older copy in their Tern themes directory.
    settings["theme"] = "Dark"
    theme = settings.get("theme_dark")
    if not isinstance(theme, str) or not theme.strip():
        theme = THEME_NAME
    theme = theme.strip()
    settings["theme_dark"] = theme
    if theme == THEME_NAME:
        target = themes / f"{THEME_NAME}.css"
        tmp = target.with_name(target.name + ".tmp")
        shutil.copyfile(NORD_ASSET, tmp)
        tmp.replace(target)
    # This window is ephemeral: skip first-run prompts/offers that would block
    # the control socket while the demo waits for the user.
    omp_dir = config / "omp"
    omp_dir.mkdir(parents=True, exist_ok=True)
    omp_state = omp_dir / "state.json"
    if not omp_state.exists():
        omp_state.write_text(
            json.dumps({"managed": False, "checked": 0, "no_build": False, "offered": True}, indent=2) + "\n",
            encoding="utf-8",
        )
    for marker in ("welcomed", "permissions-offered"):
        try:
            (config / marker).touch()
        except OSError:
            pass
    (config / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return config


def atomic_write(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_state(path: Path) -> dict:
    if not path.exists():
        raise RuntimeError(f"no capture state at {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def slugify(value: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in "-_.") else "-" for ch in value.strip())
    cleaned = cleaned.strip("-._")
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned or "terminal-demo"


def safe_rmtree(path: Path):
    if not path:
        return
    path = path.resolve()
    guard = Path(tempfile.gettempdir()).resolve()
    try:
        if path.name.startswith("tern-demo-") and (guard in path.parents or path.parent == guard):
            shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


def window_alive(ep: Path) -> bool:
    try:
        return bool(ctl(ep, "state", timeout=3).get("ok"))
    except Exception:
        return False


def probe_duration(ffmpeg: str, path: Path) -> float:
    ffprobe = shutil.which("ffprobe") or str(Path(ffmpeg).with_name("ffprobe"))
    proc = run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
        check=False,
    )
    try:
        return float((proc.stdout or "").strip().splitlines()[0])
    except Exception:
        return 0.0


def cmd_check(args) -> int:
    details = {"ok": False, "missing": []}
    try:
        tern = find_tern()
        details["tern"] = tern
        proc = run([tern, "--version"], check=False)
        details["version"] = (proc.stdout or proc.stderr or "").strip()
        help_dev = run([tern, "help", "dev"], check=False).stdout or ""
        details["session_record"] = "session-record start" in help_dev
        details["session_replay"] = "session-replay" in help_dev
        details["film"] = "tern film" in help_dev
    except Exception as exc:
        details["missing"].append(str(exc))

    details["webp_encoder"] = False
    try:
        ffmpeg = find_ffmpeg()
        details["ffmpeg"] = ffmpeg
        proc = run([ffmpeg, "-version"], check=False)
        first = (proc.stdout or proc.stderr or "").splitlines()
        details["ffmpeg_version"] = first[0] if first else ""
        details["ffprobe"] = bool(shutil.which("ffprobe") or Path(ffmpeg).with_name("ffprobe").exists())
        details["webp_encoder"] = ffmpeg_has_webp_anim(ffmpeg)
        if not details["webp_encoder"]:
            details["missing"].append(
                "ffmpeg lacks the libwebp_anim encoder (needed for WebP); "
                "install ffmpeg with libwebp or use --format mp4 / --format gif"
            )
    except Exception as exc:
        details["missing"].append(str(exc))

    details["nord_asset"] = NORD_ASSET.exists()
    if not details["nord_asset"]:
        details["missing"].append(f"missing Nord asset: {NORD_ASSET}")

    details["ok"] = not details["missing"] and bool(
        details.get("session_record") and details.get("session_replay") and details.get("film")
    )
    print(json.dumps(details, indent=2))
    return 0 if details["ok"] else 1


def viewport_size(ep: Path):
    try:
        stats = ctl(ep, "stats", timeout=5)
    except Exception:
        return None
    viewport = stats.get("viewport")
    if isinstance(viewport, list) and len(viewport) >= 2:
        try:
            return float(viewport[0]), float(viewport[1])
        except (TypeError, ValueError):
            return None
    return None


def viewport_matches(ep: Path, width: int, height: int, tolerance: float = 1.5) -> bool:
    size = viewport_size(ep)
    return bool(size and abs(size[0] - width) <= tolerance and abs(size[1] - height) <= tolerance)


def float_with_aerospace(name: str, warnings: list[str], *, pid: int | None = None) -> bool:
    """Float the capture window in AeroSpace so tiling cannot resize it later.

    AeroSpace re-applies its tiled layout after a plain window resize, so the
    window must be floating before it is sized and before recording starts.
    """
    exe = shutil.which("aerospace")
    if not exe:
        return False

    def find_window():
        probe = run(
            [exe, "list-windows", "--all", "--format",
             "%{window-id}\t%{app-name}\t%{window-title}\t%{app-pid}"],
            check=False,
            timeout=10,
        )
        if probe.returncode != 0:
            return None, False
        for line in (probe.stdout or "").splitlines():
            parts = line.split("\t")
            if len(parts) < 4 or parts[1] != "Tern":
                continue
            window_id, title, app_pid = parts[0], parts[2], parts[3]
            if (pid is not None and app_pid == str(pid)) or title == name:
                return window_id, True
        return None, True

    window_id = None
    deadline = time.monotonic() + 3.0
    while window_id is None:
        window_id, managed = find_window()
        if not managed:
            return False
        if window_id is not None:
            break
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.15)
    reply = run([exe, "layout", "--window-id", str(window_id), "floating"], check=False, timeout=10)
    if reply.returncode == 0:
        return True
    warnings.append(f"aerospace float failed: {(reply.stderr or reply.stdout or '').strip()}")
    return False


def ensure_capture_size(
    ep: Path, name: str, width: int, height: int, warnings: list[str], *, pid: int | None = None
):
    """Make the live capture window's viewport exactly width x height CSS px.

    Tern replays the recording at the take's viewport, so the recording window
    must match the output size; otherwise full-screen programs (neovim, tmux)
    redraw against the wrong grid and the film shows garbled rows. A tiling
    window manager such as AeroSpace can tile the window right after a resize
    that looked successful, so float it first and verify the size holds.
    """
    def try_resize() -> bool:
        try:
            ctl(ep, f"resize {width} {height}", timeout=5)
        except Exception:
            pass
        deadline = time.monotonic() + 1.6
        while time.monotonic() < deadline:
            if viewport_matches(ep, width, height):
                # Let a tiling window manager re-apply its layout, then confirm
                # the size we set is the one that stays.
                time.sleep(0.35)
                if viewport_matches(ep, width, height):
                    return True
            time.sleep(0.15)
        return False

    floated = float_with_aerospace(name, warnings, pid=pid)
    for _ in range(3):
        if try_resize():
            return
        if not floated:
            floated = float_with_aerospace(name, warnings, pid=pid)
        time.sleep(0.25)
    size = viewport_size(ep)
    observed = f"{size[0]:.0f}x{size[1]:.0f}" if size else "unknown"
    raise RuntimeError(
        f"could not size the capture window to {width}x{height} (viewport is {observed}); "
        "a tiling window manager may be forcing the size. Float the Tern window or choose a "
        "smaller size, then start again."
    )


def film_theme_look(settings: dict, themes_dir: Path) -> str | None:
    """Built-in theme look for the film chrome, derived from the user's theme."""
    name = settings.get("theme_dark") or settings.get("theme")
    if not isinstance(name, str) or not name.strip():
        return "dark-nord"
    name = name.strip()
    sheet = themes_dir / f"{name}.css"
    if sheet.is_file():
        try:
            text = sheet.read_text(encoding="utf-8", errors="replace")
            match = re.search(r'@import\s+["\']([^"\']+)["\']', text)
        except Exception:
            match = None
        if match:
            look = match.group(1).strip()
            if look:
                return look
        return "dark-nord"
    # No local CSS sheet: the name is one of Tern's built-in themes/looks.
    return name


def film_setup_commands(settings: dict, themes_dir: Path) -> tuple[list[str], str | None]:
    """Style commands the film replay needs; film restores only sizes/appearance."""
    commands: list[str] = []
    look = film_theme_look(settings, themes_dir)
    theme_command = f"theme dark {json.dumps(look)}" if look else None
    if theme_command:
        commands.append(theme_command)
    for key, command in (
        ("font_family", "font-family"),
        ("ui_font", "ui-font"),
        ("code_font", "code-font"),
    ):
        families = settings.get(key)
        if isinstance(families, str) and families.strip():
            commands.append(f"{command} {json.dumps(families.strip())}")
    return commands, theme_command


def inject_setup(take: dict, commands: list[str]):
    setup = take.get("setup")
    if not isinstance(setup, list):
        setup = []
        take["setup"] = setup
    index = next(
        (i for i, line in enumerate(setup) if isinstance(line, str) and line.startswith("session-replay")),
        len(setup),
    )
    for command in commands:
        if command not in setup:
            setup.insert(index, command)
            index += 1


def animated_dimensions(width: int, height: int) -> tuple[int, int]:
    """Animated image size: at most ANIMATED_MAX_WIDTH wide, preserving aspect, even height."""
    out_w = min(int(width), ANIMATED_MAX_WIDTH)
    if out_w <= 0:
        return out_w, 0
    out_h = max(2, int(round(height * out_w / width / 2.0)) * 2)
    return out_w, out_h


def encode_mp4(ffmpeg: str, raw_video: Path, video: Path, lead: float, work: Path) -> None:
    encode = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    if lead > 0.05:
        encode += ["-ss", f"{lead:.3f}"]
    encode += [
        "-i", str(raw_video),
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(video),
    ]
    proc = subprocess.run(encode, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not video.exists():
        raise RuntimeError(f"ffmpeg encode failed: {(proc.stderr or '').strip()}\nState and logs kept at {work}")


def encode_webp(ffmpeg: str, raw_video: Path, webp_path: Path, lead: float, work: Path) -> None:
    """Animated WebP from the raw film render."""
    encode = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    if lead > 0.05:
        encode += ["-ss", f"{lead:.3f}"]
    vf = f"fps={ANIMATED_FPS},scale='min({ANIMATED_MAX_WIDTH},iw)':-2:flags=lanczos"
    encode += [
        "-i", str(raw_video),
        "-vf", vf,
        "-an",
        "-c:v", "libwebp_anim",
        "-lossless", "0",
        "-preset", "text",
        "-quality", "80",
        "-loop", "0",
        str(webp_path),
    ]
    proc = subprocess.run(
        encode, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300
    )
    if proc.returncode != 0 or not webp_path.exists():
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"ffmpeg WebP encode failed: {detail}\nState and logs kept at {work}")


def encode_gif(ffmpeg: str, raw_video: Path, gif_path: Path, lead: float, work: Path) -> None:
    """Two-pass palettegen/paletteuse GIF from the raw film render."""
    palette = work / "palette.png"
    vf = f"fps={ANIMATED_FPS},scale='min({ANIMATED_MAX_WIDTH},iw)':-2:flags=lanczos"
    prefix = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    if lead > 0.05:
        prefix += ["-ss", f"{lead:.3f}"]

    palette_cmd = prefix + [
        "-i", str(raw_video),
        "-vf", f"{vf},palettegen=max_colors=256:stats_mode=full",
        str(palette),
    ]
    proc = subprocess.run(
        palette_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300
    )
    if proc.returncode != 0 or not palette.exists():
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"ffmpeg GIF palette failed: {detail}\nState and logs kept at {work}")

    gif_cmd = prefix + [
        "-i", str(raw_video),
        "-i", str(palette),
        "-filter_complex",
        f"{vf}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
        "-an",
        "-loop", "0",
        str(gif_path),
    ]
    proc = subprocess.run(
        gif_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300
    )
    if proc.returncode != 0 or not gif_path.exists():
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"ffmpeg GIF encode failed: {detail}\nState and logs kept at {work}")


def cmd_start(args) -> int:
    name = slugify(args.name)
    formats = parse_formats(args.format)
    out_root = Path(args.out).expanduser().resolve()
    out_dir = out_root / name
    cwd = Path(args.cwd).expanduser().resolve()
    if not cwd.is_dir():
        raise RuntimeError(f"start directory does not exist: {cwd}")
    width, height = SIZES[args.size]
    find_tern()
    ffmpeg = find_ffmpeg()
    if "webp" in formats and not ffmpeg_has_webp_anim(ffmpeg):
        raise RuntimeError(
            "ffmpeg lacks the libwebp_anim encoder needed for WebP output; "
            "install ffmpeg with libwebp or use --format mp4 / --format gif"
        )

    state_file = current_state_path()
    if state_file.exists():
        try:
            old = load_state(state_file)
            if old.get("endpoint") and window_alive(Path(old["endpoint"])):
                raise RuntimeError(
                    f"a capture is already active ({old.get('name')}); finish or cancel it first: {state_file}"
                )
        except RuntimeError:
            raise
        except Exception:
            pass

    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"tern-demo-{name}-"))
    config = seed_config(work)
    capture_settings = json.loads((config / "settings.json").read_text(encoding="utf-8"))
    theme_name = capture_settings.get("theme_dark") or THEME_NAME
    ep = work / "control.sock"
    rec = work / "recording"
    log_path = work / "window.log"
    env = os.environ.copy()
    env["TERN_CONFIG_DIR"] = str(config)
    env["TERN_DAEMON_SOCKET"] = str(work / "daemon.sock")

    tern = find_tern()
    with open(log_path, "wb") as log:
        proc = subprocess.Popen(
            [tern, "--control", str(ep), "--dir", str(cwd)],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )

    warnings: list[str] = []
    try:
        state = wait_for_state(ep)
        if not state.get("ok"):
            raise RuntimeError("Tern window answered state with ok=false")

        def must(line: str, *, optional: bool = False):
            reply = ctl(ep, line)
            if not reply.get("ok"):
                message = f"ctl {line!r} failed: {reply.get('error')}"
                if optional:
                    warnings.append(message)
                else:
                    raise RuntimeError(message)
            return reply

        must("appearance dark", optional=True)
        try:
            must(f"theme dark {json.dumps(theme_name)}", optional=True)
        except Exception as exc:
            warnings.append(str(exc))

        # Clear startup noise before the recording starts. Wait for the prompt
        # first so setup commands do not block on the window's first settle.
        if wait_for_prompt(ep, 10):
            ctl(ep, 'type "clear"')
            ctl(ep, "key Enter")
            wait_for_prompt(ep, 5)
            time.sleep(0.25)
        must(f"rename {json.dumps(name)}", optional=True)
        # Size the window before recording: session-replay re-renders the take
        # at the recorded viewport, so the capture viewport must equal output.
        ensure_capture_size(ep, name, width, height, warnings, pid=proc.pid)

        start_reply = must(f"session-record start {shlex.quote(str(rec))}")
        if not rec.exists():
            raise RuntimeError("Tern reported recording start but the recording directory is missing")

        # The take keeps the window viewport from the moment recording starts.
        # Confirm it now instead of discovering a mismatch only at finish.
        meta_path = rec / "meta.json"
        recorded = None
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
            viewport = (meta.get("window") or {}).get("viewport")
            if isinstance(viewport, list) and len(viewport) >= 2:
                try:
                    recorded = (float(viewport[0]), float(viewport[1]))
                    break
                except (TypeError, ValueError):
                    pass
            time.sleep(0.1)
        if recorded and (abs(recorded[0] - width) > 2 or abs(recorded[1] - height) > 2):
            raise RuntimeError(
                f"recording started at {recorded[0]:g}x{recorded[1]:g} instead of {width}x{height}; "
                "a tiling window manager resized the capture window. Keep the Tern window floating "
                "(AeroSpace: `aerospace layout --window-id <id> floating`) and start again."
            )

        state_data = {
            "version": 1,
            "name": name,
            "out_dir": str(out_dir),
            "width": width,
            "height": height,
            "formats": list(formats),
            "theme": theme_name,
            "cwd": str(cwd),
            "work": str(work),
            "config": str(config),
            "endpoint": str(ep),
            "window_pid": proc.pid,
            "recording_dir": str(rec),
            "started_at": datetime.now(timezone.utc).isoformat(),
            "warnings": warnings,
        }
        atomic_write(work / "state.json", state_data)
        atomic_write(state_file, state_data)
    except Exception:
        try:
            ctl(ep, "session-record stop", timeout=10)
        except Exception:
            pass
        try:
            ctl(ep, "quit", timeout=5)
        except Exception:
            pass
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except Exception:
                pass
        raise

    payload = {
        "ok": True,
        "recording": True,
        "name": name,
        "state_file": str(state_file),
        "output_dir": str(out_dir),
        "size": f"{width}x{height}",
        "formats": list(formats),
        "cwd": str(cwd),
        "window_log": str(log_path),
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Recording is live in the dedicated Tern window '{name}'.")
        print(f"State: {state_file}")
        print("Do the demo in that window, then run finish to render the media.")
    return 0


def stop_window(state: dict, warnings: list[str]):
    ep = Path(state["endpoint"])
    stop_reply = None
    try:
        stop_reply = ctl(ep, "session-record stop", timeout=20)
        if not stop_reply.get("ok"):
            warnings.append(f"session-record stop: {stop_reply.get('error')}")
    except Exception as exc:
        warnings.append(f"session-record stop: {exc}")

    try:
        ctl(ep, "quit", timeout=5)
    except Exception:
        pass
    pid = state.get("window_pid")
    if pid:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.1)
        else:
            try:
                os.killpg(pid, signal.SIGTERM)
            except Exception:
                pass
    return stop_reply


def cmd_cancel(args) -> int:
    state_path = Path(args.state).expanduser().resolve() if args.state else current_state_path()
    state = load_state(state_path)
    warnings: list[str] = []
    stop_window(state, warnings)
    work = Path(state.get("work", ""))
    safe_rmtree(work)
    out_dir = Path(state.get("out_dir", ""))
    try:
        if out_dir.is_dir() and not any(out_dir.iterdir()):
            out_dir.rmdir()
    except Exception:
        pass
    try:
        state_path.unlink()
    except FileNotFoundError:
        pass
    payload = {"ok": True, "cancelled": True, "name": state.get("name"), "warnings": warnings}
    print(json.dumps(payload, indent=2) if args.json else f"Cancelled capture '{state.get('name')}'.")
    return 0


def flatten_plan(plan: dict, width: int, height: int):
    take = plan.get("takes", {}).get("main")
    if not isinstance(take, dict):
        raise RuntimeError("film plan has no main take")
    recorded_w = float(take.get("width") or 0.0)
    recorded_h = float(take.get("height") or 0.0)
    if abs(recorded_w - width) > 2 or abs(recorded_h - height) > 2:
        raise RuntimeError(
            f"recording window is {recorded_w:g}x{recorded_h:g} but this capture requested "
            f"{width}x{height}; replaying a terminal at a different grid garbles full-screen "
            "programs. Start a new capture with the window at the requested size."
        )
    plan["style"] = "flat"
    plan["width"] = width
    plan["height"] = height
    plan["fps"] = FPS
    take["width"] = width
    take["height"] = height
    take["scale"] = 1
    for shot in plan.get("shots", []):
        shot["camera"] = [
            {
                "beat": 0.0,
                "target": "window",
                "follow": False,
                "look": None,
                "focus": None,
                "zoom": None,
                "pitch": 0.0,
                "yaw": 0.0,
                "roll": 0.0,
                "aperture": 0.0,
                "ambient": 1.0,
                "dim": 1.0,
                "ease": "inout",
                "padding": 0.0,
                "z": 0.0,
            }
        ]
        shot["lifts"] = []
    return take


def cmd_finish(args) -> int:
    state_path = Path(args.state).expanduser().resolve() if args.state else current_state_path()
    state = load_state(state_path)
    work = Path(state["work"])
    rec = Path(state["recording_dir"])
    out_dir = Path(state["out_dir"])
    name = state["name"]
    width, height = int(state["width"]), int(state["height"])
    warnings: list[str] = []
    tern = find_tern()
    ffmpeg = find_ffmpeg()
    stop_window(state, warnings)

    if not (rec / "meta.json").is_file():
        raise RuntimeError(
            f"recording was not saved (window may have been closed before stopping): {rec}\n"
            f"State and logs kept at {work}"
        )

    film_env = os.environ.copy()
    film_env["TERN_CONFIG_DIR"] = state["config"]
    film_cache = work / "film-cache"
    raw_plan = work / "plan.json"
    render = run(
        [tern, "film", str(rec), "--plan", str(raw_plan), "--cache", str(film_cache)],
        env=film_env,
        timeout=180,
        check=False,
    )
    if render.returncode != 0 or not raw_plan.exists():
        detail = (render.stderr or render.stdout or "").strip()
        raise RuntimeError(f"tern film --plan failed: {detail}\nState and logs kept at {work}")

    plan = json.loads(raw_plan.read_text(encoding="utf-8"))
    take = flatten_plan(plan, width, height)
    rec_meta = json.loads((rec / "meta.json").read_text(encoding="utf-8"))
    rec_settings = (rec_meta.get("window") or {}).get("settings") or {}
    setup_commands, theme_command = film_setup_commands(rec_settings, Path(state["config"]) / "themes")
    inject_setup(take, setup_commands)
    flat_plan = work / "plan-flat.json"
    flat_plan.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

    raw_video = work / "raw.mp4"

    def render_flat():
        return run(
            [tern, "film", str(flat_plan), "--out", str(raw_video), "--cache", str(film_cache)],
            env=film_env,
            timeout=300,
            check=False,
        )

    render = render_flat()
    if (render.returncode != 0 or not raw_video.exists()) and theme_command:
        detail = (render.stderr or render.stdout or "").strip()
        if "no theme called" in detail:
            take["setup"] = [line for line in take.get("setup", []) if line != theme_command]
            flat_plan.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
            warnings.append(f"film chrome theme {theme_command!r} is unavailable; used the default dark theme")
            render = render_flat()
    if render.returncode != 0 or not raw_video.exists():
        detail = (render.stderr or render.stdout or "").strip()
        raise RuntimeError(f"tern film render failed: {detail}\nState and logs kept at {work}")

    events = take.get("events") or []
    cmd_ats = []
    for event in events:
        if str(event.get("cmd") or "").strip():
            try:
                cmd_ats.append(float(event.get("at", 0.0)))
            except Exception:
                pass
    bpm = float(plan.get("bpm") or 120.0)
    beat_seconds = 60.0 / bpm
    first_s = (min(cmd_ats) if cmd_ats else 0.0) * beat_seconds
    raw_duration = probe_duration(ffmpeg, raw_video)
    lead = max(0.0, first_s - 0.35)
    if raw_duration and lead > raw_duration - 1.0:
        lead = 0.0

    if "formats" in state:
        formats = parse_formats(state["formats"])
    else:
        formats = parse_formats(state.get("format", DEFAULT_FORMAT))
    want_webp = "webp" in formats
    want_mp4 = "mp4" in formats
    want_gif = "gif" in formats

    video: Path | None = None
    if want_mp4:
        video = out_dir / f"{name}.mp4"
        encode_mp4(ffmpeg, raw_video, video, lead, work)

    webp: Path | None = None
    webp_width: int | None = None
    webp_height: int | None = None
    if want_webp:
        webp = out_dir / f"{name}.webp"
        encode_webp(ffmpeg, raw_video, webp, lead, work)
        webp_width, webp_height = animated_dimensions(width, height)

    gif: Path | None = None
    gif_width: int | None = None
    gif_height: int | None = None
    if want_gif:
        gif = out_dir / f"{name}.gif"
        encode_gif(ffmpeg, raw_video, gif, lead, work)
        gif_width, gif_height = animated_dimensions(width, height)

    poster = out_dir / f"{name}.poster.png"
    sheet_source = video if video is not None else webp if webp is not None else gif
    if sheet_source is None:
        raise RuntimeError(f"no output format selected for {name!r}")
    final_duration = 0.0
    for candidate in (video, gif):
        if candidate is not None:
            final_duration = probe_duration(ffmpeg, candidate)
            if final_duration:
                break
    if not final_duration and raw_duration:
        final_duration = max(0.0, raw_duration - lead)
    plan_to = float(plan.get("to") or 0.0)
    poster_time = lead + max(0.0, final_duration * 0.75)
    poster_beat = poster_time / beat_seconds if beat_seconds else poster_time
    if plan_to > 0:
        poster_beat = max(0.0, min(poster_beat, plan_to - 0.05))
    still = run(
        [tern, "film", str(flat_plan), "--still", f"{poster_beat:.3f}", "--out", str(poster), "--cache", str(film_cache)],
        env=film_env,
        timeout=180,
        check=False,
    )
    if still.returncode != 0 or not poster.exists():
        warnings.append(f"poster still failed: {(still.stderr or still.stdout or '').strip()}")

    sheet: Path | None = out_dir / f"{name}.sheet.png"
    if final_duration > 0.2:
        rate = 4.0 / max(final_duration, 0.4)
        sheet_filter = f"fps={rate:.4f},scale=640:-2,tile=2x2:padding=6:margin=6"
        sheet_proc = subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(sheet_source),
             "-vf", sheet_filter, "-frames:v", "1", str(sheet)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if sheet_proc.returncode != 0 or not sheet.exists():
            warnings.append(f"contact sheet failed: {(sheet_proc.stderr or '').strip()}")
            sheet = None
    else:
        sheet = None

    embed = out_dir / "embed.md"
    poster_name = poster.name if poster.exists() else ""
    media_lines = []
    if webp is not None:
        media_lines.append(f"- WebP: [{webp.name}]({webp.name})")
    if video is not None:
        media_lines.append(f"- Video: [{video.name}]({video.name})")
    if gif is not None:
        media_lines.append(f"- GIF: [{gif.name}]({gif.name})")
    lines = [f"# {name}", ""] + media_lines
    if poster.exists():
        lines.append(f"- Poster: [{poster.name}]({poster.name})")
    if sheet is not None and sheet.exists():
        lines.append(f"- Contact sheet: [{sheet.name}]({sheet.name})")

    specs = []
    if webp is not None:
        specs.append(f"WebP {webp_width}×{webp_height} @ {ANIMATED_FPS} fps")
    if video is not None:
        specs.append(f"MP4 {width}×{height} H.264 / yuv420p")
    if gif is not None:
        specs.append(f"GIF {gif_width}×{gif_height} @ {ANIMATED_FPS} fps")
    summary = f"**{final_duration:.1f}s** · " + " · ".join(specs) + ", no audio."
    lines += ["", summary, "", "## Embed", "", "MkDocs / Markdown:", ""]

    snippets: list[tuple[str, list[str]]] = []
    if webp is not None:
        snippets.append(("WebP", ["```markdown", f"![{name}]({webp.name})", "```"]))
    if video is not None:
        snippets.append(
            (
                "Video (MP4)",
                [
                    "```html",
                    '<video controls width="100%"' + (f' poster="{poster_name}"' if poster_name else "") + ">",
                    f'  <source src="{video.name}" type="video/mp4">',
                    "</video>",
                    "```",
                ],
            )
        )
    if gif is not None:
        snippets.append(("GIF", ["```markdown", f"![{name}]({gif.name})", "```"]))
    multi = len(snippets) > 1
    for index, (label, block) in enumerate(snippets):
        if index:
            lines.append("")
        if multi:
            lines += [f"{label}:", ""]
        lines += block
    lines.append("")

    alternatives = [fmt for fmt in ("mp4", "gif") if fmt in formats]
    alt_text = " or ".join(f"`.{fmt}`" for fmt in alternatives)
    conf_lines = []
    slack_lines = []
    if webp is not None:
        conf_lines.append(
            "Confluence: attach the `.webp`, then **Insert → Image** (or drag it onto the page)."
        )
        if alternatives:
            conf_lines.append(f"If your Confluence does not animate WebP, use the {alt_text} instead.")
        else:
            conf_lines.append(
                "If your Confluence does not animate WebP, re-render with `--format mp4` or `--format gif`."
            )
        slack_lines.append("Slack: drag the `.webp` into the message box.")
        if alternatives:
            slack_lines.append(f"If your Slack client does not animate WebP, use the {alt_text} instead.")
        else:
            slack_lines.append(
                "If your Slack client does not animate WebP, re-render with `--format mp4` or `--format gif`."
            )
    if video is not None:
        conf_lines.append("Confluence: attach the `.mp4`, then **Insert → Media** and pick it.")
        slack_lines.append("Slack: drag the `.mp4` into the message box; it plays inline.")
    if gif is not None:
        conf_lines.append("Confluence: attach the `.gif`, then **Insert → Image** and pick it.")
        slack_lines.append("Slack: drag the `.gif` into the message box; it plays inline.")
    lines += conf_lines + [""] + slack_lines + [""]
    embed.write_text("\n".join(lines), encoding="utf-8")

    webp_size_bytes = webp.stat().st_size if webp is not None else None
    video_size_bytes = video.stat().st_size if video is not None else None
    gif_size_bytes = gif.stat().st_size if gif is not None else None
    size_bytes = (
        webp_size_bytes
        if webp_size_bytes is not None
        else video_size_bytes
        if video_size_bytes is not None
        else gif_size_bytes
    )
    # The temp recording holds everything the terminal showed: remove it after rendering.
    safe_rmtree(work)
    try:
        state_path.unlink()
    except FileNotFoundError:
        pass

    payload = {
        "ok": True,
        "name": name,
        "formats": formats,
        "webp": str(webp) if webp is not None else None,
        "webp_width": webp_width,
        "webp_height": webp_height,
        "webp_size_bytes": webp_size_bytes,
        "video": str(video) if video is not None else None,
        "gif": str(gif) if gif is not None else None,
        "gif_width": gif_width,
        "gif_height": gif_height,
        "poster": str(poster) if poster.exists() else None,
        "sheet": str(sheet) if sheet is not None and sheet.exists() else None,
        "embed": str(embed),
        "width": width,
        "height": height,
        "duration_seconds": round(final_duration, 2),
        "size_bytes": size_bytes,
        "video_size_bytes": video_size_bytes,
        "gif_size_bytes": gif_size_bytes,
        "lead_trimmed_seconds": round(lead, 2),
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        if webp is not None:
            print(
                f"WebP: {webp} ({webp_width}x{webp_height}, {ANIMATED_FPS} fps, {final_duration:.1f}s, "
                f"{(webp_size_bytes or 0) / 1024:.0f} KB)"
            )
        if video is not None:
            print(
                f"Video: {video} ({width}x{height}, {final_duration:.1f}s, "
                f"{(video_size_bytes or 0) / 1024:.0f} KB)"
            )
        if gif is not None:
            print(
                f"GIF: {gif} ({gif_width}x{gif_height}, {ANIMATED_FPS} fps, {final_duration:.1f}s, "
                f"{(gif_size_bytes or 0) / 1024:.0f} KB)"
            )
        if poster.exists():
            print(f"Poster: {poster}")
        if sheet is not None and sheet.exists():
            print(f"Sheet: {sheet}")
        print(f"Embed notes: {embed}")
        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tern-demo", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="verify tern, ffmpeg and required Tern features")
    check.set_defaults(func=cmd_check)

    start = sub.add_parser("start", help="open the capture window and start recording")
    start.add_argument("--name", required=True, help="demo name (folder and file stem)")
    start.add_argument("--out", required=True, help="output root folder")
    start.add_argument("--cwd", default=os.getcwd(), help="start directory for the demo tab")
    start.add_argument("--size", choices=sorted(SIZES), default="1920x1080")
    start.add_argument(
        "--format",
        default=DEFAULT_FORMAT,
        help="output format(s): webp (default), mp4, gif, all, or comma-separated e.g. webp,mp4",
    )
    start.add_argument("--json", action="store_true")
    start.set_defaults(func=cmd_start)

    finish = sub.add_parser("finish", help="stop recording and render artefacts")
    finish.add_argument("--state", help="state file from start (default: last capture)")
    finish.add_argument("--json", action="store_true")
    finish.set_defaults(func=cmd_finish)

    cancel = sub.add_parser("cancel", help="stop and discard the capture")
    cancel.add_argument("--state", help="state file from start (default: last capture)")
    cancel.add_argument("--json", action="store_true")
    cancel.set_defaults(func=cmd_cancel)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        eprint("interrupted")
        return 130
    except Exception as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            eprint(f"error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
