"""Read-only verification of GT3's global malloc allocation over Arcade enter/exit/reenter."""
import argparse, hashlib, json
from pathlib import Path

START, END = 0x004B2C10, 0x01F00000
POINTER, SIZE = 0x009C4100, 0x8000
MENU_SIZE, ALLOC = 0x380000, 0xFFFFFFFF

def analyze(snapshot):
    blocks = snapshot["blocks"]
    errors = list(snapshot.get("errors", []))
    ctl = [int(x, 16) for x in snapshot["object"]]
    if len(ctl) != 6 or ctl[:2] != [START, END]:
        errors.append("bad global arena")
    if not blocks or blocks[0][0] != ctl[2] or blocks[-1][1] != END:
        errors.append("bad chain endpoints")
    if snapshot.get("n") != len(blocks):
        errors.append("incorrect block count")
    for index, (addr, nxt, pf, nf) in enumerate(blocks):
        if addr & 15 or nxt & 15 or nxt <= addr or nxt > END:
            errors.append(f"invalid block at {addr:#x}")
        if index + 1 < len(blocks) and nxt != blocks[index + 1][0]:
            errors.append(f"broken link at {addr:#x}")
        if (pf == ALLOC) != (nf == ALLOC):
            errors.append(f"mixed allocation markers at {addr:#x}")
    owned = [b for b in blocks if b[0] == POINTER - 16 and
             b[1] - b[0] - 16 == SIZE and b[2:] == [ALLOC, ALLOC]]
    backing = [b[0] + 16 for b in blocks if b[2:] == [ALLOC, ALLOC]
               and b[1] - b[0] - 16 == MENU_SIZE]
    return {"errors": errors, "persistent_allocated": len(owned) == 1,
            "arcade_backing": [f"0x{x:08X}" for x in backing],
            "blocks": len(blocks), "allocated": sum(b[2:] == [ALLOC, ALLOC] for b in blocks),
            "sha256": hashlib.sha256(json.dumps(blocks, separators=(",", ":")).encode()).hexdigest()}

def verify(entered, exited, reentered):
    stages = {n: analyze(s) for n, s in [("first_arcade", entered),
                                        ("title", exited), ("second_arcade", reentered)]}
    failed = []
    for name, stage in stages.items():
        if stage["errors"] or not stage["persistent_allocated"]:
            failed.append(f"{name}: broken chain or unowned 32 KiB block")
    if len(stages["first_arcade"]["arcade_backing"]) != 1:
        failed.append("first Arcade backing missing")
    if stages["title"]["arcade_backing"]:
        failed.append("Arcade backing not freed on title")
    if len(stages["second_arcade"]["arcade_backing"]) != 1:
        failed.append("second Arcade backing missing")
    if stages["first_arcade"]["sha256"] != stages["second_arcade"]["sha256"]:
        failed.append("Arcade layouts differ")
    if stages["title"]["sha256"] == stages["first_arcade"]["sha256"]:
        failed.append("title layout never changed")
    return {"passed": not failed, "failed_checks": failed,
            "persistent_pointer": f"0x{POINTER:08X}", "persistent_size": SIZE,
            "stages": stages,
            "limitations": "Allocated markers and menu lifecycle only, not no-pause installation, EE execution or race."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("first_arcade", "title", "second_arcade"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    result = verify(*(json.loads(getattr(args, n).read_text())
                      for n in ("first_arcade", "title", "second_arcade")))
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
