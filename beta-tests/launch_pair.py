"""Local Windows hands-on beta launchers. Paths are remembered per machine."""
import configparser
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SETTINGS = HERE / "local-paths.json"
ARCADE = Path(r"D:\Gaming\ROMs\ARCADE\SYS2X6")
GT3_DISC = Path(r"D:\Gaming\ROMs\PS2\Gran Turismo 3 - A-spec (USA) (v1.10).iso")
GAMES = {
    "TC2_US": ("SLUS-20219", "retail", "Two-console link"),
    "TC3_US": ("SLUS-20645", "retail", "Two-console link"),
    "TC3_JP": ("SLPS-25290", "retail", "Experimental two-console link"),
    "SS2_US": ("SLUS-20243", "retail", "Experimental two-console link"),
    "GT3_US_110": ("PBPX-95503", "retail", "v1.10 only; experimental two-console PINE relay"),
    "COBRA_JP": ("NM00021-JP", "arcade", "CBR1 link, readers and printing; Windows beta"),
    "COBRA_EX": ("NM00021-EX", "arcade", "CBR2 link, readers and printing"),
    "RRV3A": ("NM00001-3A", "arcade", "RRV3 Ver. A; set PCB IDs LEFT and RIGHT"),
    "TC3_ARCADE_JP": ("NM00012-JP", "arcade", "Experimental link; set Link as 2P on one cabinet"),
    "TC3_ARCADE_EX": ("NM00012-EX", "arcade", "Experimental link; set Link as 2P on one cabinet"),
    "TC3_ARCADE_US": ("NM00012-US", "arcade", "Experimental link; set Link as 2P on one cabinet"),
    "TC4_ARCADE_US": ("NM00032-US", "arcade", "Four-frame packet trial; use super256 and Link as 2P on one cabinet"),
    "TC4_ARCADE": ("NM00032-JP", "arcade", "Four-frame packet trial; use super256 and Link as 2P on one cabinet"),
    "TC4_NATIVE": ("NM00032-JP", "arcade", "Native link; use super256 and independent cabinet profiles"),
}


def choose(paths, key, label, candidates=()):
    saved = paths.get(key)
    if saved and Path(saved).is_file():
        return Path(saved).resolve()
    default = next((p for p in candidates if p.is_file()), None)
    if default:
        return default.resolve()
    while True:
        value = input(f'{label}' + (f' [{default}]' if default else '') + ': ').strip().strip('"')
        if not value and not default:
            continue
        path = Path(os.path.expandvars(value)).expanduser() if value else default
        if path.is_file():
            path = path.resolve()
            paths[key] = str(path)
            return path
        print("File not found:", path)


def second_manifest(first, serial):
    target = first.with_name(serial + "-2P.acgame")
    if target.exists():
        return target
    config = configparser.ConfigParser(interpolation=None)
    config.read(first, encoding="utf-8-sig")
    sram = Path(config.get("data", "sram", fallback="sram.bin"))
    config.set("data", "sram", str(sram.with_name(sram.stem + "-2p" + sram.suffix)))
    # Keep relative media paths anchored beside the original manifest.
    with target.open("x", encoding="utf-8") as out:
        config.write(out, space_around_delimiters=False)
    return target


def plan(game, paths, *, create_missing_manifest=True):
    serial, family, notes = GAMES[game]
    print(game, serial, notes, sep=" | ", flush=True)
    commands = []
    media = None
    for slot in (1, 2):
        folders = ("SYS2x6", "SYS2x6-P2") if family == "arcade" else ("PS2-TC", "PS2-TC-P2")
        defaults = [Path(r"C:\Games\Emulators") / folders[slot - 1] / "pcsx2-qt.exe"]
        exe = choose(paths, f"{family}.exe{slot}", f"Player {slot} portable emulator EXE", defaults)
        if family == "arcade":
            dirs = [ARCADE / "_ACGAME", ARCADE]
            stem = serial
            if slot == 2:
                dirs = [ARCADE / "Player2", media.parent, ARCADE / "_ACGAME" / "Player2", *dirs]
                stem += "-2P"
            suffixes = ("(1)", "", " (1)") if game == "RRV3A" else ("", "(1)", " (1)")
            names = [stem + suffix + ".acgame" for suffix in suffixes]
            key = f"{game}.pcb{slot}"
            saved = paths.get(key)
            if saved:
                dirs.insert(0, Path(saved).parent)
            candidates = [d / name for name in names for d in dirs]
            if saved and Path(saved).name.casefold() != names[0].casefold():
                replacement = next((p for p in candidates if p.is_file()), None)
                if replacement:
                    paths[key] = str(replacement.resolve())
            if create_missing_manifest and slot == 2 and not any(p.is_file() for p in candidates) and not Path(paths.get(key, "")).is_file():
                candidates = [second_manifest(media, serial)]
            media = choose(paths, key, f"Player {slot} .acgame", candidates)
        elif game == "GT3_US_110" and GT3_DISC.is_file():
            media = GT3_DISC.resolve()
        elif media is None:
            media = choose(paths, game + ".disc", f"Disc image for {serial}")
        commands.append((exe, media))
    if commands[0][0].parent.samefile(commands[1][0].parent):
        raise ValueError("Choose two separate portable emulator directories.")
    if family == "arcade" and commands[0][1].samefile(commands[1][1]):
        raise ValueError("Choose separate cabinet manifests with independent SRAM.")
    return commands


def save_paths(paths):
    with tempfile.NamedTemporaryFile(mode="w", dir=HERE, delete=False, encoding="utf-8") as f:
        json.dump(paths, f, indent=2)
    os.replace(f.name, SETTINGS)


def native_cobra_paths(revision):
    """Reuse the regular beta path resolver without creating source manifests."""
    if revision not in ("EX", "JP"):
        raise ValueError("Cobra revision must be EX or JP.")
    game = "COBRA_" + revision
    paths = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    commands = plan(game, paths, create_missing_manifest=False)
    for slot, (exe, media) in enumerate(commands, 1):
        paths[f"arcade.exe{slot}"] = str(exe)
        paths[f"{game}.pcb{slot}"] = str(media)
    save_paths(paths)
    return commands


def run_native_cobra(revision):
    pairs = native_cobra_paths(revision)
    parent = Path.home() / "PiNE.LINK-Cobra-native-runs"
    parent.mkdir(exist_ok=True)
    output = parent / uuid.uuid4().hex
    for slot, (exe, media) in enumerate(pairs, 1):
        print(f"Player {slot}: {exe} | {media}", flush=True)
    print("Native Cobra beta: original portable installations and original game assets (writable).", flush=True)
    print("Startup-only INI overrides are backed up and restored after the owned emulators exit.", flush=True)
    print("Ctrl+C ends the native session; do not change emulator settings during the trial.", flush=True)
    print("Close previous emulators, START_RELAY.cmd and other PINE clients. Do not reset or load states.", flush=True)
    # PCSX2x6 v0.3.0+ reads and prints Cobra cards itself; PiNE.READER is opt-in legacy.
    readers = os.environ.get("PINE_NATIVE_READERS") == "1"
    print("Legacy PiNE.READER readers and print capture enabled (PCSX2x6 before v0.3.0 only)." if readers else
          "Link only: the emulator's built-in card reader handles cards.", "Logs:", output, flush=True)
    result = subprocess.run([
        sys.executable, "-m", "research.cobra_native_windows",
        "--exes", *(str(exe) for exe, _ in pairs),
        "--games", *(str(media) for _, media in pairs),
        "--revision", revision, "--output", str(output), "--confirm-in-place",
        *(["--readers"] if readers else []),
    ], cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f"Native Cobra trial exited with code {result.returncode}.")


def native_tc4_paths():
    """Same remembered paths as the TC4 arcade launchers; prompts only if none exist."""
    paths = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    for slot in (1, 2):
        key = f"TC4_NATIVE.pcb{slot}"
        if not Path(paths.get(key, "")).is_file():
            for source in ("TC4_ARCADE", "TC4_ARCADE_US"):
                saved = paths.get(f"{source}.pcb{slot}", "")
                if saved and Path(saved).is_file():
                    paths[key] = saved
                    break
    commands = plan("TC4_NATIVE", paths, create_missing_manifest=False)
    save_paths(paths)
    return commands


def run_native_tc4():
    pairs = native_tc4_paths()
    parent = Path.home() / "PiNE.LINK-TC4-native-runs"
    parent.mkdir(exist_ok=True)
    output = parent / uuid.uuid4().hex
    for slot, (exe, media) in enumerate(pairs, 1):
        print(f"Player {slot}: {exe} | {media}", flush=True)
    timeout = os.environ.get("TC4_RX_TIMEOUT_MS")
    completion = os.environ.get("TC4_RPC_COMPLETION") or "poll"
    print("Native TC4 beta:", completion, "completion | receive timeout", (timeout + " ms") if timeout else "off", "| Logs:", output, flush=True)
    print("Native TC4 beta: your installations and game files are used in place (no copies).", flush=True)
    print("Startup-only INI overrides are backed up and restored after the owned emulators exit.", flush=True)
    print("Close previous emulators, START_RELAY.cmd and other PINE clients. Do not reset or load states.", flush=True)
    result = subprocess.run([
        sys.executable, "-m", "research.tc4.automatic_windows",
        "--exes", *(str(exe) for exe, _ in pairs),
        "--games", *(str(media) for _, media in pairs),
        "--output", str(output), "--confirm-in-place",
    ], cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f"Native TC4 trial exited with code {result.returncode}.")


def main(game):
    if os.name != "nt":
        raise ValueError("These launchers require Windows.")
    if not (ROOT / "START_RELAY.cmd").is_file():
        raise ValueError("Place beta-tests directly inside your PiNE.LINK checkout.")
    if game in ("COBRA_NATIVE_EX", "COBRA_NATIVE_JP"):
        return run_native_cobra(game.rsplit("_", 1)[1])
    if game == "TC4_NATIVE":
        return run_native_tc4()
    paths = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    commands = plan(game, paths)
    save_paths(paths)
    print("Use PINE 28011 / 28012 and independent portable profiles. Close both previous guests.")
    tc4_trial = game in ("TC4_ARCADE", "TC4_ARCADE_US")
    if tc4_trial:
        input("Close any running PiNE.LINK hub and previous guests, then press Enter to launch TC4. ")
    elif os.environ.get("PINE_REUSE_HUB") != "1":
        args = ["--tc3-link", "28011", "28012"] if game.startswith("TC3_ARCADE_") else []
        hub = subprocess.Popen([os.environ["COMSPEC"], "/d", "/c", "START_RELAY.cmd", *args],
                               cwd=ROOT, creationflags=subprocess.CREATE_NEW_CONSOLE)
        time.sleep(2)
        if hub.poll() is not None:
            raise RuntimeError("START_RELAY.cmd exited before the guests launched.")
    for slot, (exe, media) in enumerate(commands, 1):
        guest = subprocess.Popen([str(exe), "-portable", "--", str(media)], cwd=exe.parent)
        print(f"Player {slot}: PID {guest.pid}, {media}", flush=True)

    if tc4_trial:
        input("When both cabinets reach attract mode, press Enter to start the TC4 packet trial. ")
        result = subprocess.run([sys.executable, str(ROOT / "research/tc4/pair_trial.py"),
                                 "28011", "28012", "--count", "4"], cwd=ROOT)
        if result.returncode:
            raise RuntimeError(f"TC4 packet trial exited with code {result.returncode}.")
        input("Four frames accepted each way. Press Enter to close this window. ")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, ValueError, RuntimeError, KeyError, EOFError) as exc:
        print("Launch stopped:", exc, file=sys.stderr)
        sys.exit(1)
