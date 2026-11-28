"""Nonblocking reset input helpers."""


def linux_reset_key(stdin):
    if not stdin.isatty():
        return False
    import select
    return bool(select.select([stdin], [], [], 0)[0]) and stdin.readline().strip().lower() in ('r', 'reset')


def windows_reset_key(stdin):
    if not stdin.isatty():
        return False
    import msvcrt
    return msvcrt.kbhit() and msvcrt.getwch().lower() == 'r'
