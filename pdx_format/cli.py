"""Command-line interface for pdx-format."""
import sys
import os
import argparse

from .config import FormatConfig
from .constants import BOM_ONLY_EXTENSIONS
from .file_io import process_text, format_file, REFUSED
from . import brace
from .ignore import IGNORE_FILE, is_ignored

FORMAT_EXTENSIONS = {'.txt', '.gui'} | BOM_ONLY_EXTENSIONS


def expand_targets(paths, extensions, quiet=False):
    """Expand files and directories into a flat file list. Directories are
    searched recursively for matching extensions, skipping tool/VCS dirs.
    A named file with another extension (.json, for example) is refused:
    the formatter would rewrite it as Paradox script.
    Returns (files, missing_count), where missing counts refused files too."""
    from pathlib import Path
    files = []
    missing = 0
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            if p.suffix.lower() not in extensions:
                missing += 1
                if not quiet:
                    print(f"Skipped {raw}: pdx-format handles only "
                          f"{', '.join(sorted(extensions))} files", file=sys.stderr)
                continue
            files.append(raw)
        elif p.is_dir():
            found = []
            for ext in sorted(extensions):
                found.extend(sorted(p.rglob(f"*{ext}")))
            files.extend(str(f) for f in found
                         if not brace.EXCLUDE_PARTS.intersection(f.parts))
        else:
            missing += 1
            if not quiet:
                print(f"File not found: {raw}", file=sys.stderr)
    return files, missing


def main():
    parser = argparse.ArgumentParser(
        description='Format Paradox Interactive script files (.txt, .gui, .yml)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  pdx-format file.txt                    Format file in place
  pdx-format *.txt                       Format all .txt files
  pdx-format some/dir                    Format a directory recursively
  pdx-format --check file.txt            Check if formatting needed
  pdx-format --diff file.txt             Show diff of changes
  pdx-format --brace file.txt            Check brace balance only (pdx-brace)
  cat file.txt | pdx-format -            Format stdin to stdout
        """
    )
    parser.add_argument('files', nargs='*',
                        help='Files or directories to format (use - for stdin)')
    parser.add_argument('--check', action='store_true',
                        help='Check if files need formatting (exit 1 if changes needed)')
    parser.add_argument('--diff', action='store_true', help='Show diff of changes')
    parser.add_argument('--brace', action='store_true',
                        help='Check brace balance only, no formatting '
                             '(exit 1 if problems found)')
    parser.add_argument('--context', type=int, default=2, metavar='N',
                        help='Context lines around --brace problems (default: 2)')
    parser.add_argument('--no-compact', action='store_true',
                        help='Disable compacting of small blocks')
    parser.add_argument('--compact-limit', type=int, default=2, metavar='N',
                        help='Max key-value pairs in a compact single-line block (default: 2)')
    parser.add_argument('--compact-max-chars', type=int, default=120, metavar='N',
                        help='Max characters for a compact single-line block (default: 120)')
    parser.add_argument('--block-spacing', type=int, default=1, metavar='N',
                        help='Blank lines between top-level blocks (default: 1)')
    bom = parser.add_mutually_exclusive_group()
    bom.add_argument('--bom', dest='bom', action='store_const', const=True,
                     help='Add a UTF-8 BOM to every file (default: keep each file as it is)')
    bom.add_argument('--no-bom', dest='bom', action='store_const', const=False,
                     help='Remove the UTF-8 BOM from every file (default: keep each file as it is)')
    parser.add_argument('--stdin-filename', metavar='PATH',
                        help='With -, the path of the file being formatted: if it is '
                             f'excluded by {IGNORE_FILE}, or is a .yml file, the input '
                             'is written back unchanged')
    parser.add_argument('--no-ignore', action='store_true',
                        help=f'Format files even if {IGNORE_FILE} excludes them')
    parser.add_argument('-q', '--quiet', action='store_true',
                        help='Suppress output except errors')

    args = parser.parse_args()

    if not args.files:
        parser.print_help()
        sys.exit(0)

    # Brace-check mode (merged pdx-brace)
    if args.brace:
        if args.files == ['-']:
            problems = brace.check_text(sys.stdin.read(), '<stdin>', args.context)
            for p in problems:
                print(p)
                print()
            if problems:
                print(f"Found {len(problems)} brace problem"
                      f"{'s' if len(problems) != 1 else ''}")
            elif not args.quiet:
                print("All balanced (stdin)")
            sys.exit(1 if problems else 0)
        sys.exit(brace.run_check(args.files, args.context, args.quiet))

    config = FormatConfig(
        no_compact=args.no_compact,
        compact_limit=args.compact_limit,
        compact_max_chars=args.compact_max_chars,
        block_spacing=args.block_spacing,
        add_bom=args.bom,
    )

    # Handle stdin
    if args.files == ['-']:
        sys.stdin.reconfigure(encoding='utf-8')
        sys.stdout.reconfigure(encoding='utf-8')
        content = sys.stdin.read()
        name = args.stdin_filename
        if name and (os.path.splitext(name)[1].lower() in BOM_ONLY_EXTENSIONS
                     or (not args.no_ignore and is_ignored(name))):
            sys.stdout.write(content)
            sys.exit(0)
        new_content, _ = process_text(content, config, name)
        sys.stdout.write(new_content)
        sys.exit(0)

    # Process files
    needs_formatting = []
    formatted = []
    files, missing = expand_targets(args.files, FORMAT_EXTENSIONS, args.quiet)
    errors = missing > 0
    if not args.no_ignore:
        kept = [f for f in files if not is_ignored(f)]
        if not args.quiet and len(kept) != len(files):
            print(f"Skipped {len(files) - len(kept)} file(s) listed in {IGNORE_FILE}")
        files = kept

    for filepath in files:
        if not os.path.isfile(filepath):
            errors = True
            if not args.quiet:
                print(f"File not found: {filepath}", file=sys.stderr)
            continue

        changed = format_file(filepath, config, check_only=args.check, show_diff=args.diff)
        if changed:
            if args.check:
                needs_formatting.append(filepath)
            else:
                formatted.append(filepath)

    # Output results
    if not args.quiet and not args.diff:
        if args.check:
            if needs_formatting:
                print(f"Would reformat: {', '.join(needs_formatting)}")
            else:
                print("All files are formatted correctly")
        else:
            if formatted:
                print(f"Formatted: {', '.join(formatted)}")

    if REFUSED and not args.quiet:
        print(f"Left {len(REFUSED)} file(s) unformatted because formatting them "
              f"was not safe (see errors above)", file=sys.stderr)
    if args.check and needs_formatting:
        sys.exit(1)
    sys.exit(1 if errors or REFUSED else 0)


def brace_main():
    if len(sys.argv) < 2:
        print("Usage: pdx-brace <file|dir> [--context N]")
        sys.exit(1)
    sys.argv = [sys.argv[0], '--brace'] + sys.argv[1:]
    main()
