"""Conservative Windows path and tree validation for disposable profiles.

The caller must control the parent and keep the source inactive. This is not
a sandbox against processes running under the same Windows account.
"""
import os
from pathlib import Path, PureWindowsPath
import stat

_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$',
             *(f'COM{i}' for i in '123456789¹²³'),
             *(f'LPT{i}' for i in '123456789¹²³')}


def component(name):
    if (not name or name in ('.', '..') or name[-1] in ' .'
            or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name)
            or name.split('.')[0].rstrip(' ').upper() in _RESERVED):
        raise ValueError(f'unsafe Windows path component: {name!r}')
    return name


def relative_parts(value):
    path = PureWindowsPath(value)
    if not value or path.anchor or not path.parts:
        raise ValueError('nonempty relative Windows path required')
    # PureWindowsPath normalizes dots and redundant separators; validate raw
    # components too, so no alternative spellings of a writable path pass.
    parts = value.replace('\\', '/').split('/')
    return tuple(component(p) for p in parts)


def local_directory(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or str(path).startswith('\\\\'):
        raise ValueError('absolute local directory required')
    for item in (*reversed(path.parents), path):
        info = item.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError(f'non-directory or reparse point: {item}')
    return path.resolve(strict=True)


def identity(info):
    if not info.st_ino:
        raise ValueError('filesystem does not provide stable file identity')
    return info.st_dev, info.st_ino


def scan_tree(root, *, ignore_root_lock=False):
    """Return independent regular entries, rejecting links and name aliases.

    No traversal through junctions, symlinks or other reparse points.
    Root lock exclusion is only for an already-held qualification lock.
    """
    root = local_directory(root)
    seen = {identity(root.stat())}
    entries = []
    pending = [root]
    while pending:
        parent = pending.pop()
        names = set()
        for path in sorted(parent.iterdir(), key=lambda p: p.name.casefold()):
            name = component(path.name).casefold()
            if name in names:
                raise ValueError(f'case-insensitive duplicate name: {path}')
            names.add(name)
            if ignore_root_lock and parent == root and name == '.pinelink-qualification.lock':
                continue
            info = path.lstat()
            if getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError(f'reparse point in profile: {path}')
            directory = stat.S_ISDIR(info.st_mode)
            if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
                raise ValueError(f'not an independent regular file: {path}')
            key = identity(info)
            if key in seen:
                raise ValueError(f'duplicate filesystem identity: {path}')
            seen.add(key)
            entries.append((path.relative_to(root), directory, info))
            if directory:
                pending.append(path)
    return entries


def overlap(a, b):
    return a == b or a in b.parents or b in a.parents


def checked_relative(root, value, *, directory=False):
    """Validate existing prefixes, including prefixes of a missing target."""
    parts = relative_parts(value)
    target = root
    for index, part in enumerate(parts):
        target = target / part
        try:
            info = target.lstat()
        except FileNotFoundError:
            continue
        if getattr(info, 'st_file_attributes', 0) & 0x400 or stat.S_ISLNK(info.st_mode):
            raise ValueError(f'reparse or symlink path: {target}')
        if directory or index < len(parts)-1:
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError(f'expected directory: {target}')
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f'expected independent file: {target}')
    return target
