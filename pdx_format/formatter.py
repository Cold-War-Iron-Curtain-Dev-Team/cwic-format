"""AST to formatted text output."""
from .config import FormatConfig
from .constants import (
    COMPACT_SUFFIXES, NON_COMPACT_SUFFIXES, KEYWORDS_TO_UPPER,
    NON_NEGATABLE_SCOPES,
)


def _block_head(node, key=None):
    """Render `key mid_key op val_key {`; a keyless block renders as a bare `{`."""
    key = node.get('key') if key is None else key
    mid_key_str = f" {node.get('mid_key')}" if node.get('mid_key') else ""
    op_str = f" {node.get('op')}" if node.get('op') else ""
    val_key_str = f" {node.get('val_key')}" if node.get('val_key') else ""
    head = f"{key}{mid_key_str}{op_str}{val_key_str}"
    return f"{head} {{" if head else "{"


def _find_prev_non_comment(children, i):
    """Walk backwards to find the previous non-comment node."""
    for j in range(i - 1, -1, -1):
        if children[j].get('type') != 'comment':
            return children[j]
    return None


def _is_expanded_block(child, depth, config):
    """Check if a block child would be rendered as expanded (multi-line)."""
    if not isinstance(child.get('val'), list) or child.get('type') != 'node':
        return False
    child_key = child.get('key', '')
    child_depth = depth + 1
    can_compact = (
        not config.no_compact and
        child_depth > 0 and
        not child_key.endswith(NON_COMPACT_SUFFIXES)
    )
    return not (can_compact and should_be_compact(child, config))


def _should_add_blank_within_block(child, i, children, depth, config,
                                   prev_is_expanded, prev_is_block,
                                   prev_was_comment, prev_was_header,
                                   is_comment, is_expanded, is_block,
                                   comment_is_header, child_key):
    """Determine whether to insert a blank line before a child node inside a block."""
    if i == 0:
        return False

    add_space = False
    if ((not is_comment and (not prev_was_comment or prev_was_header)) or
            (comment_is_header and not prev_was_comment) or
            (is_comment and prev_is_block)):
        if depth == 0:
            if is_block or prev_is_block:
                add_space = True
        else:
            if is_expanded or prev_is_expanded:
                add_space = True

    # Suppress blanks in certain cases
    if add_space and is_block:
        # else/else_if must stay adjacent to their preceding if/else_if
        if child_key in ('else', 'else_if'):
            add_space = False
        elif (child_key.endswith(COMPACT_SUFFIXES) or
                child_key in KEYWORDS_TO_UPPER):
            add_space = False
        else:
            prev_node = _find_prev_non_comment(children, i)
            if prev_node and isinstance(prev_node.get('val'), list):
                prev_key = prev_node.get('key')
                if child_key == prev_key and child_key not in NON_NEGATABLE_SCOPES:
                    add_space = False
                elif prev_key and (prev_key.endswith(COMPACT_SUFFIXES) or
                                   prev_key in KEYWORDS_TO_UPPER):
                    add_space = False
            elif prev_node and prev_node.get('key') in ("exists", "optimize_memory"):
                add_space = False

    # Preserve user's intentional blank lines
    if not add_space and child.get('_blank_before'):
        add_space = True

    # Suppress blanks inside small parent blocks (e.g. set_variable with name + value)
    if add_space and depth > 0:
        real_children = [c for c in children if c.get('type') != 'comment']
        if len(real_children) <= config.compact_limit:
            add_space = False

    # The two rules below stop the formatter from inserting a blank; a blank
    # the author typed stays.
    user_blank = bool(child.get('_blank_before'))

    # Suppress blank after limit inside conditionals
    if add_space and prev_is_expanded and not user_blank:
        prev_node = _find_prev_non_comment(children, i)
        if prev_node and prev_node.get('key') in ('limit', 'trigger'):
            add_space = False

    # Suppress blanks between consecutive compact one-liners (scalars or compact blocks)
    if add_space and not is_expanded and not user_blank:
        prev_node = _find_prev_non_comment(children, i)
        if prev_node and not _is_expanded_block(prev_node, depth, config):
            add_space = False

    return add_space


def _find_if_else_chain(node, siblings):
    """Find all block nodes in the if/else_if/else chain containing node."""
    key = node.get('key', '')
    if key not in ('if', 'else_if', 'else'):
        return None

    idx = None
    for i, s in enumerate(siblings):
        if s is node:
            idx = i
            break
    if idx is None:
        return None

    def _adjacent_block(from_idx, direction):
        j = from_idx + direction
        while 0 <= j < len(siblings):
            if siblings[j].get('type') != 'comment':
                return siblings[j].get('key', ''), j
            j += direction
        return None, None

    chain_indices = [idx]
    j, current_key = idx, key
    while current_key in ('else', 'else_if'):
        pk, pi = _adjacent_block(j, -1)
        if pk in ('if', 'else_if'):
            chain_indices.insert(0, pi)
            current_key = pk
            j = pi
        else:
            break

    j = idx
    while True:
        nk, ni = _adjacent_block(j, 1)
        if nk in ('else_if', 'else'):
            chain_indices.append(ni)
            j = ni
        else:
            break

    if len(chain_indices) < 2:
        return None
    return [siblings[i] for i in chain_indices]


def should_be_compact(node, config, siblings=None):
    """Determine if a block node should be rendered on a single line."""
    if node.get('type') != 'node':
        return False
    val = node.get('val')
    if not isinstance(val, list):
        return False

    key = node.get('key', '')
    cm_close = node.get('_cm_close', "")

    # A comment after the opening brace has no place on a one-line block
    if node.get('_cm_open'):
        return False

    # Any child comment prevents compacting
    for c in val:
        if c.get('type') == 'comment':
            return False

    children = [c for c in val if c['type'] == 'node']

    if len(children) > config.compact_limit:
        return False
    if key.endswith(NON_COMPACT_SUFFIXES):
        return False

    total_len = len(key) + 6
    for child in children:
        if child.get('_cm_preceding') or child.get('_cm_open'):
            return False
        if child.get('_cm_inline') or child.get('_cm_close'):
            return False
        child_key = child.get('key', '')
        child_val = child.get('val')

        if isinstance(child_val, list):
            if len([c for c in child_val if c['type'] == 'node']) > config.compact_limit:
                return False
            if not should_be_compact(child, config):
                return False
            child_len = sum(
                len(c.get('key', '')) + len(str(c.get('val', ''))) + 4
                for c in child_val if c['type'] == 'node'
            )
            child_len += len(child_key) + 6
        else:
            child_len = len(child_key) + len(str(child_val or '')) + 4
        total_len += child_len

    if total_len > config.compact_max_chars and not cm_close:
        return False

    if siblings is not None:
        chain = _find_if_else_chain(node, siblings)
        if chain is not None:
            for member in chain:
                if member is not node and not should_be_compact(member, config):
                    return False

    return True


def node_to_string(node, depth=0, *, config, be_compact=False, siblings=None):
    """Convert a single AST node to its formatted string representation."""
    indent = "\t" * depth

    if node.get('type') == 'comment':
        return f"{indent}{node['val'].rstrip()}"

    if node.get('type') == 'raw_block':
        raw = node['val'].rstrip()
        # Single-line raw blocks: preserve as-is with indentation
        if '\n' not in raw:
            return f"{indent}{raw}"
        # Multi-line raw blocks: re-indent the closing brace. Strip exactly one
        # '}': rstrip('}') would also eat a nested block's brace before it.
        content = raw[:-1].rstrip()
        return f"{indent}{content}\n{indent}}}"

    key = node.get('key')
    op = node.get('op')

    # Block node (has children)
    if isinstance(node.get('val'), list):
        return _block_node_to_string(node, depth, config=config, be_compact=be_compact, siblings=siblings)

    # Scalar node
    val = node.get('val')
    cm_inline = node.get('_cm_inline', "")
    if cm_inline and not cm_inline[0].isspace():
        cm_inline = " " + cm_inline
    if val is None:
        return f"{indent}{key}{cm_inline}"
    op_str = f" {op}" if op else ""
    return f"{indent}{key}{op_str} {val}{cm_inline}"


def _child_signature(nd):
    """Structural signature: the tuple of child keys inside a compact one-liner."""
    return tuple(c.get('key') for c in nd['val'] if c.get('type') == 'node')


def _align_compact_runs(lines, compact_entries, depth, config):
    """Align children across runs of consecutive structurally-matching compact one-liners."""
    if len(compact_entries) < 2:
        return

    runs = []
    current_run = [compact_entries[0]]
    for entry in compact_entries[1:]:
        prev_entry = current_run[-1]
        if (entry[0] == prev_entry[0] + 1 and
                _child_signature(entry[1]) == _child_signature(prev_entry[1])):
            current_run.append(entry)
        else:
            if len(current_run) >= 2:
                runs.append(current_run)
            current_run = [entry]
    if len(current_run) >= 2:
        runs.append(current_run)

    indent = "\t" * (depth + 1)
    for run in runs:
        all_child_strs = []
        for _, nd in run:
            child_strs = [
                node_to_string(c, depth=-1, config=config, be_compact=True)
                for c in nd['val'] if c.get('type') == 'node'
            ]
            all_child_strs.append(child_strs)

        num_cols = len(all_child_strs[0])
        for pos in range(num_cols - 1):
            max_w = max(len(cs[pos]) for cs in all_child_strs)
            for cs in all_child_strs:
                cs[pos] = cs[pos].ljust(max_w)

        keys = [nd.get('key') for _, nd in run]
        cm_closes = [nd.get('_cm_close', '') for _, nd in run]
        max_key = max(len(k) for k in keys)

        for i, (line_idx, nd) in enumerate(run):
            head = _block_head(nd, key=keys[i].ljust(max_key))
            joined = " ".join(all_child_strs[i])
            lines[line_idx] = f"{indent}{head} {joined} }}{cm_closes[i]}"


def _block_node_to_string(node, depth, *, config, be_compact=False, siblings=None):
    """Format a block node (one with children in a list)."""
    indent = "\t" * depth
    key = node.get('key')
    op = node.get('op')
    children = node['val']
    cm_open = node.get('_cm_open', "")
    cm_close = node.get('_cm_close', "")

    # Try compact rendering
    is_compactable = False
    if (not config.no_compact and not be_compact and depth and
            not key.endswith(NON_COMPACT_SUFFIXES)):
        is_compactable = should_be_compact(node, config, siblings=siblings)

    if be_compact or is_compactable:
        result = _try_compact_render(node, children, depth, config, be_compact, cm_close)
        if result is not None:
            return result

    # Expanded rendering
    # GUI 'types' declarations need brace on new line
    if key == 'types' and node.get('val_key') and not op:
        lines = [f"{indent}{key} {node.get('val_key')}", f"{indent}{{{cm_open}"]
    else:
        lines = [f"{indent}{_block_head(node)}{cm_open}"]

    prev_was_header = False
    prev_was_comment = False
    prev_is_block = False
    prev_is_expanded = False
    compact_entries = []

    for i, child in enumerate(children):
        is_comment = child.get('type') == 'comment'
        is_block = isinstance(child.get('val'), list)
        child_key = child.get('key')
        is_expanded = _is_expanded_block(child, depth, config) if is_block else False
        comment_is_header = is_comment and child.get('val', '').startswith('##')

        if _should_add_blank_within_block(
            child, i, children, depth, config,
            prev_is_expanded, prev_is_block,
            prev_was_comment, prev_was_header,
            is_comment, is_expanded, is_block,
            comment_is_header, child_key,
        ):
            lines.append("")

        child_str = node_to_string(child, depth + 1, config=config, siblings=children)
        line_idx = len(lines)
        lines.append(child_str)

        if is_block and '\n' not in child_str:
            compact_entries.append((line_idx, child))

        prev_was_header = comment_is_header
        prev_was_comment = is_comment
        prev_is_block = is_block
        prev_is_expanded = is_expanded

    _align_compact_runs(lines, compact_entries, depth, config)

    lines.append(f"{indent}}}{cm_close}")
    formatted_str = "\n".join(lines)

    # For switch blocks, use raw text if it's more compact
    if node.get('_raw') and node.get('key') == 'switch':
        raw_val = node['_raw']
        if raw_val.count('\n') < formatted_str.count('\n'):
            content = raw_val.rstrip()[:-1].rstrip()
            return f"{indent}{content}\n{indent}}}"

    return formatted_str


def _try_compact_render(node, children, depth, config, be_compact, cm_close):
    """Try to render a block node as a single compact line. Returns string or None."""
    if node.get('_cm_open'):
        return None
    indent = "\t" * depth
    key = node.get('key')
    op = node.get('op')
    child_strs = []
    is_compactable = True

    for c in children:
        if not be_compact and not cm_close:
            if c.get('_cm_inline'):
                cm_close = c.get('_cm_inline', '')
                del c['_cm_inline']
            elif c.get('_cm_close'):
                cm_close = c.get('_cm_close', '')
                del c['_cm_close']
        elif (be_compact or not cm_close) and (c.get('_cm_inline') or c.get('_cm_close')):
            is_compactable = False
            break
        if is_compactable:
            s = node_to_string(c, depth=-1, config=config, be_compact=True)
            child_strs.append(s)

    if not is_compactable:
        return None

    joined = " ".join(child_strs)
    return f"{indent}{_block_head(node)} {joined} }}{cm_close}"


def block_to_string(block_list, config):
    """Convert a top-level AST (list of nodes) to formatted text."""
    lines = []
    prev_was_header = False
    prev_was_comment = False
    prev_is_block = False
    i = 0

    for node in block_list:
        is_comment = node['type'] == 'comment'
        comment_is_header = False
        is_var = False
        key = None
        is_block = False

        if is_comment:
            comment_text = node['val'][1:]
            comment_is_header = comment_text.startswith(('#', '}', ' }'))
        else:
            if node['type'] == 'node':
                is_block = isinstance(node['val'], list)
                key = node.get('key', '')
                if key and not is_block and key.startswith('@'):
                    is_var = True
            elif node['type'] == 'raw_block':
                is_block = True

        cm_open = node.get('_cm_open')
        hoisted = node['type'] == 'node' and is_block and cm_open
        if hoisted:
            # The hoisted brace-line comment prints first, and the next pass
            # parses it as a standalone comment; space it as one.
            hoisted_header = cm_open.strip()[1:].startswith(('#', '}', ' }'))
            add_space = (hoisted_header and not prev_was_comment and i) or prev_is_block
        else:
            add_space = (
                (not is_comment and not is_var and
                 (not prev_was_comment or prev_was_header or is_block)) or
                (comment_is_header and not prev_was_comment and i) or
                (is_comment and prev_is_block)
            )
        # Preserve user's intentional blank lines
        if not add_space and i and node.get('_blank_before'):
            add_space = True
        if add_space:
            count = config.block_spacing if prev_is_block else 1
            lines.extend([""] * count)

        i += 1
        prev_was_header = comment_is_header
        prev_was_comment = is_comment
        prev_is_block = is_block

        node_to_print = node
        if hoisted:
            # Hoist the brace-line comment above the block. Add the blank line a
            # standalone comment gets before a block, so the next pass, which
            # parses the hoisted comment as standalone, changes nothing.
            lines.append(cm_open.strip())
            lines.append("")
            node_to_print = node.copy()
            del node_to_print['_cm_open']

        lines.append(node_to_string(node_to_print, depth=0, config=config))

    return "\n".join(lines)
