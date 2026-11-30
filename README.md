# cwic-format

Safe CLI formatter for Paradox Interactive script files (`.txt`, `.gui`),
maintained for the Cold War: Iron Curtain HOI4 mod.

Fork of [mikejaklitsch/pdx-format](https://github.com/mikejaklitsch/pdx-format),
itself based on [F1r3Pr1nc3's paradox-formatter](https://github.com/F1r3Pr1nc3/paradox-formatter)
(both MIT).

## What this fork changes

Upstream pdx-format could change what the game reads. This fork changes only
layout, and refuses to write any file where it cannot prove that:

- **No case rewriting.** Upstream lowercased `ROOT`/`FROM`/`PREV` together
  with everything after the dot (`ROOT.currentMoney` became
  `root.currentmoney`), and changed `or`/`Yes` etc. HOI4 variable names are
  case-sensitive and localisation still used the old names. All of that is gone.
- **Escaped quotes in strings.** `"name = \"1st Division\" ..."` was split
  across lines inside the string. Strings now end only at an unescaped `"`
  (the brace checker reads them the same way).
- **`?` fallbacks.** `var?365` was spaced to `var ? 365`; it is now kept as
  one word.
- **BOM kept as it is.** Upstream added a UTF-8 BOM to every file. Now each
  file keeps its own; `--bom` / `--no-bom` force one or the other.
- **Localisation untouched.** `.yml` files are never rewritten.
- **No blank line at the start of a file**, and multi-line raw blocks
  (`inverted_switch`) no longer lose a `}` when they end in `}}`.
- **Independent safety check** (`pdx_format/verify.py`). After formatting, a
  separate character scanner, sharing no code with the formatter's tokenizer,
  compares input and output. Code tokens must match exactly (including case),
  words and strings that were glued together must stay glued, and no comment
  may be lost. If anything differs the file is left unchanged and an error is
  printed.

Tested on the whole Cold War: Iron Curtain mod (10,486 `.txt`/`.gui`/`.gfx`/`.yml`
files): 7,596 files reformatted with code tokens identical to the original,
no BOM changes, no `.yml`/`.gfx` changes, and a second run changes nothing.
11 files were refused: one with unbalanced braces, and ten that are prose or
localisation saved as `.txt`, or use unusual glued strings.

### What formatting still does

Layout only, but it is an opinionated layout, not just re-indentation:
tab indentation, spaces around `=`, aligned `=` in runs of similar lines,
one statement per line, short blocks (2 entries, 120 chars) put on one line
(`--no-compact` turns that off), blank lines between top-level blocks
(`--block-spacing N`), comments after an opening brace moved above the block,
and `#comment` written as `# comment`. Machine-generated sections are
reformatted too.

## Features

- Formats Paradox script syntax (`key = value`, `key = { block }`)
- Handles GUI-specific syntax (`types Name { }`, `type name = parent { }`)
- Never compacts logical operators (AND, OR, NOT, etc.)
- Preserves comments
- Refuses malformed input (mismatched or mis-nested braces) instead of
  truncating, and pinpoints the offending brace with context
- Built-in brace checker (`--brace`): comment-aware and string-aware, so it
  handles glued comments (`foo# }`), braces in strings (`"}"`), escaped
  quotes, and multi-line string blobs in generated files

## Install

Python 3.10+, no dependencies.

```bash
pip install git+https://github.com/Cold-War-Iron-Curtain-Dev-Team/cwic-format.git
pdx-format --help
```

Or run it from a checkout without installing: `python3 path/to/cwic-format/pdx-format ...`.

## Use

```bash
pdx-format path/to/file.txt          # format in place
pdx-format some/dir                  # format a directory recursively
pdx-format --check path/to/file.txt  # exit 1 if it needs formatting
pdx-format --diff path/to/file.txt   # show what would change
cat file.txt | pdx-format -          # stdin to stdout
```

Exit code is 1 if any file was refused (brace errors, failed safety check).

## Excluding files

Put a `.cwicformatignore` in the mod folder (or any parent of the files) to
keep files out of formatting, e.g. generated files that a check compares byte
for byte, or files your own scripts edit with layout-dependent regexes:

```
# whole folder
history/states/
# a path; * also matches across folders
common/scripted_effects/*_generated.txt
# no '/': this name anywhere
atlas.txt
```

The nearest ignore file walking up from each file applies. Named files and
directories are both filtered; `--no-ignore` overrides it. The VS Code
extension passes the file name (`--stdin-filename`), so format-on-save honours
it too and never reformats `.yml`.

## GitHub Action for a mod repository

Formats the `.txt`/`.gui` files changed by each push and commits the result.
Put it in the mod repo as `.github/workflows/format.yml`:

```yaml
name: Format
on:
  push:
    branches: [development-branch]
permissions:
  contents: write
jobs:
  format:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install git+https://github.com/Cold-War-Iron-Curtain-Dev-Team/cwic-format.git
      - name: Format changed files
        env:
          BEFORE: ${{ github.event.before }}
        run: |
          if [ "$BEFORE" = "0000000000000000000000000000000000000000" ]; then BEFORE=HEAD~1; fi
          git diff --name-only --diff-filter=AM -z "$BEFORE" HEAD -- '*.txt' '*.gui' \
            | xargs -0 -r pdx-format -q || echo "::warning::some files were left unformatted, see log"
      - name: Commit
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898579+github-actions[bot]@users.noreply.github.com"
          git commit -am "Format changed script files" || exit 0
          git push
```

Pushes made with the default `GITHUB_TOKEN` do not trigger workflows, so
the format commit does not run the workflow again.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Brace Checking

```bash
pdx-format --brace file.txt          # pinpoint unbalanced braces
pdx-format --brace some/dir          # check all .txt/.gui recursively
pdx-format --brace file.txt --context 5
cat file.txt | pdx-format --brace -  # check stdin
```

`pdx-brace` remains available as a thin alias taking the same arguments.
Formatting a file with brace problems automatically prints the same
pinpoint report instead of a bare "mismatched braces" count.

## VS Code Extension Installation

```bash
# Copy extension to VS Code extensions directory
cp -r vscode-extension ~/.vscode-server/extensions/local.pdx-format-1.0.0/
# Or for local VS Code:
cp -r vscode-extension ~/.vscode/extensions/local.pdx-format-1.0.0/
```

Then reload VS Code and configure in `.vscode/settings.json`:

```json
{
    "[paradox]": {
        "editor.defaultFormatter": "local.pdx-format",
        "editor.formatOnSave": true
    },
    "files.associations": {
        "*.txt": "paradox",
        "*.gui": "paradox"
    }
}
```

## Configuration

The extension looks for `pdx-format` at `~/.local/bin/pdx-format` by default. Override with:

```json
{
    "pdxFormat.formatterPath": "/custom/path/to/pdx-format"
}
```

## Supported Games

Should work with any Paradox game using the clausewitz script format:
- Europa Universalis V
- Victoria 3
- Crusader Kings 3
- Hearts of Iron IV
- Stellaris

## License

MIT. See `LICENSE`; the vendored pdx-utilities modules keep their own
licence in `pdx_format/_shared/LICENSE`.
