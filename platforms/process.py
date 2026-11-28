"""Linux process identity evidence."""
from pathlib import Path


def linux_process_fields(pid):
    if type(pid) is not int or pid <= 0:
        return None
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        if not boot or fields[0] in ('Z', 'X', 'x'):
            return None
        return pid, int(fields[19]), boot
    except (OSError, ValueError, IndexError):
        return None
