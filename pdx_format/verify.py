"""Independent check that formatting changed only layout.

This deliberately does not reuse the formatter's regex tokenizer: a bug in
that tokenizer (for example a string pattern that stopped at an escaped \\")
would otherwise hide itself, because the same mistake would be made reading
both the input and the output. This is a plain character scanner written to
the engine's rules:

  - whitespace separates tokens and is otherwise meaningless;
  - '#' outside a string starts a comment that runs to the end of the line;
  - '"' starts a string, a backslash escapes the next character, and the
    string ends at the next unescaped '"' (it may span lines);
  - '{', '}', '=', '<', '>', '!', and the pairs '<=', '>=', '!=', '?=' are
    operators; everything else is part of a word.

The formatted text is accepted only if:
  1. its code tokens equal the original's exactly, in order and in case;
  2. two words or strings that were glued together (no whitespace between
     them) are still glued, and two that were apart are still apart, since
     the engine would read `a"b"` and `a "b"` differently;
  3. it has the same comments, compared as a multiset after normalising
     the space after '#' (comments may move, e.g. a brace-line comment is
     hoisted above its block, but none may be lost or altered).
"""

_OPS2 = ('<=', '>=', '!=', '?=')
_OPS1 = set('{}=<>!')


def scan(text):
    """Return (code, comments).

    code is a list of (kind, value, spaced_before) with kind 'op', 'word' or
    'str'; comments is a list of comment strings.
    """
    code, comments = [], []
    i, n = 0, len(text)
    spaced = True
    while i < n:
        ch = text[i]
        if ch in ' \t\r\n\f\v﻿':
            spaced = True
            i += 1
        elif ch == '#':
            j = text.find('\n', i)
            j = n if j < 0 else j
            comments.append(text[i:j])
            spaced = True
            i = j
        elif ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == '\\' else 1
            j = min(j + 1, n)
            code.append(('str', text[i:j], spaced))
            spaced = False
            i = j
        elif text[i:i + 2] in _OPS2:
            code.append(('op', text[i:i + 2], spaced))
            spaced = False
            i += 2
        elif ch in _OPS1:
            code.append(('op', ch, spaced))
            spaced = False
            i += 1
        else:
            j = i
            while (j < n and text[j] not in ' \t\r\n\f\v﻿#"{}=<>!'
                   and text[j:j + 2] != '?='):
                j += 1
            code.append(('word', text[i:j], spaced))
            spaced = False
            i = j
    return code, comments


def _norm_comment(c):
    c = c.rstrip()
    if not c.startswith('##') and len(c) > 1 and not c[1].isspace():
        c = '# ' + c[1:]
    return c


def layout_only(before, after):
    """Return None if `after` differs from `before` only in layout, otherwise
    a short description of the first real difference."""
    code_a, com_a = scan(before)
    code_b, com_b = scan(after)
    for k, (a, b) in enumerate(zip(code_a, code_b)):
        if a[1] != b[1]:
            return f"code token {k}: {a[1]!r} became {b[1]!r}"
        if k and a[0] != 'op' and code_a[k - 1][0] != 'op' and a[2] != b[2]:
            what = 'split from' if b[2] else 'glued to'
            return f"code token {k}: {a[1]!r} {what} {code_a[k - 1][1]!r}"
    if len(code_a) != len(code_b):
        return f"code token count {len(code_a)} became {len(code_b)}"
    na = sorted(_norm_comment(c) for c in com_a)
    nb = sorted(_norm_comment(c) for c in com_b)
    if na != nb:
        lost = sorted(set(na) - set(nb))
        return (f"{len(na)} comments became {len(nb)}"
                + (f"; lost {lost[0]!r}" if lost else ""))
    return None
