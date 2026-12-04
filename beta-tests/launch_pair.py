"""Local Windows hands-on beta launchers. Paths are remembered per machine."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SETTINGS = HERE / "local-paths.json"
ARCADE = Path(r"D:\Gaming\ROMs\ARCADE\SYS2X6")
GAMES = {
    "TC2_US": ("SLUS-20219", "retail", "Two-console link"),
    "TC3_US": ("SLUS-20645", "retail", "Two-console link"),
    "TC3_JP": ("SLPS-25290", "retail", "Experimental two-console link"),
    "SS2_US": ("SLUS-20243", "retail", "Experimental two-console link"),
    "GT3_US_110": ("PBPX-95503", "retail", "v1.10 only; Windows detection and dual boot, managed relay is Linux-only"),
    "COBRA_JP": ("NM00021", "arcade", "CBR1 reader and discovery"),
    "COBRA_EX": ("NM00021E", "arcade", "CBR2 link, readers and printing"),
    "RRV3A": ("NM00001", "arcade", "RRV3 Ver. A; set PCB IDs LEFT and RIGHT"),
    "TC3_ARCADE_JP": ("NM00012", "arcade", "Read-only arcade probe"),
    "TC3_ARCADE_EX": ("NM00012E", "arcade", "Read-only arcade probe"),
    "TC3_ARCADE_US": ("NM00012U", "arcade", "Read-only arcade probe"),
    "TC4_ARCADE": ("NM00032", "arcade", "Detection only"),
}


def choose(paths, key, label, candidates=()):
    saved = paths.get(key)
    if saved and Path(saved).is_file():
        return Path(saved).resolve()
    default = next((p for p in candidates if p.is_file()), None)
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


def plan(game, paths):
    serial, family, notes = GAMES[game]
    print(game, serial, notes, sep=" | ", flush=True)
    commands = []
    media = None
    for slot in (1, 2):
        defaults = []
        if family == "arcade":
            folder = "SYS2x6" if slot == 1 else "SYS2x6-P2"
            defaults = [Path(r"C:\Games\Emulators") / folder / "pcsx2-qt.exe"]
        exe = choose(paths, f"{family}.exe{slot}", f"Player {slot} portable emulator EXE", defaults)
        if family == "arcade":
            candidates = ([ARCADE / "_ACGAME", ARCADE] if slot == 1 else
                          [ARCADE / "Player2", ARCADE / "_ACGAME", ARCADE / "_ACGAME" / "Player2", ARCADE])
            filename = serial + ("" if slot == 1 else "-2p") + ".acgame"
            media = choose(paths, f"{game}.pcb{slot}", f"Player {slot} .acgame",
                           [p / filename for p in candidates])
        elif media is None:
            media = choose(paths, game + ".disc", f"Disc image for {serial}")
        commands.append((exe, media))
    if commands[0][0].parent.samefile(commands[1][0].parent):
        raise ValueError("Choose two separate portable emulator directories.")
    if family == "arcade" and commands[0][1].samefile(commands[1][1]):
        raise ValueError("Choose separate cabinet manifests with independent SRAM.")
    return commands


def main(game):
    if os.name != "nt":
        raise ValueError("These launchers require Windows.")
    if not (ROOT / "Start.cmd").is_file():
        raise ValueError("Place beta-tests directly inside your PiNE.LINK checkout.")
    paths = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    commands = plan(game, paths)
    with tempfile.NamedTemporaryFile(mode="w", dir=HERE, delete=False, encoding="utf-8") as f:
        json.dump(paths, f, indent=2)
    os.replace(f.name, SETTINGS)
    print("Use PINE 28011 / 28012 and independent portable profiles. Close both previous guests.")
    mode = input("Enter starts hub + guests; H reuses your running hub; Q cancels: ").strip().lower()
    if mode == "q":
        return
    if mode not in ("", "h"):
        raise ValueError("Unknown launch option.")
    if not mode:
        hub = subprocess.Popen([os.environ["COMSPEC"], "/d", "/c", "Start.cmd"],
                               cwd=ROOT, creationflags=subprocess.CREATE_NEW_CONSOLE)
        time.sleep(2)
        if hub.poll() is not None:
            raise RuntimeError("Start.cmd exited before the guests launched.")
    for slot, (exe, media) in enumerate(commands, 1):
        guest = subprocess.Popen([str(exe), "-portable", "--", str(media)], cwd=exe.parent)
        print(f"Player {slot}: PID {guest.pid}, {media}", flush=True)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, ValueError, RuntimeError, KeyError, EOFError) as exc:
        print("Launch stopped:", exc, file=sys.stderr)
        sys.exit(1)
