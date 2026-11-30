"""Exclude files from formatting with a `.cwicformatignore` file.

The nearest `.cwicformatignore` in a file's directory or any parent applies
(the first one found walking up; they do not combine). Patterns are relative
to the directory holding the ignore file, one per line:

    # comment
    common/scripted_effects/generated_*.txt   a path (fnmatch: * also crosses /)
    history/states/                           a folder and everything in it
    atlas.txt                                 no '/': matches the name anywhere

Lines are stripped; blank lines and lines starting with '#' are skipped.
"""
import fnmatch
import os

IGNORE_FILE = '.cwicformatignore'

_cache = {}


def _load(directory):
    """Return (base_dir, patterns) for the nearest ignore file, or None."""
    if directory in _cache:
        return _cache[directory]
    found = None
    path = os.path.join(directory, IGNORE_FILE)
    if os.path.isfile(path):
        with open(path, encoding='utf-8-sig') as f:
            pats = [ln.strip() for ln in f]
        found = (directory, [p for p in pats if p and not p.startswith('#')])
    else:
        parent = os.path.dirname(directory)
        if parent != directory:
            found = _load(parent)
    _cache[directory] = found
    return found


def _matches(rel, pattern):
    pattern = pattern.replace('\\', '/').lstrip('/')
    if pattern.endswith('/'):
        return rel.startswith(pattern) or fnmatch.fnmatchcase(rel, pattern + '*')
    if '/' not in pattern:
        return fnmatch.fnmatchcase(rel.rsplit('/', 1)[-1], pattern)
    return fnmatch.fnmatchcase(rel, pattern)


def is_ignored(filepath):
    """True if the nearest .cwicformatignore excludes filepath."""
    full = os.path.abspath(filepath)
    found = _load(os.path.dirname(full))
    if not found:
        return False
    base, patterns = found
    rel = os.path.relpath(full, base).replace(os.sep, '/')
    return any(_matches(rel, p) for p in patterns)
