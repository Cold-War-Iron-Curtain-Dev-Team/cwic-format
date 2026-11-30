"""Keyword sets and constant tuples for PDX script formatting."""

from ._shared.script_parser import RAW_BLOCKS  # noqa: E402,F401  (listed with the shared parser)

KEYWORDS_TO_UPPER = {'OR', 'NOR', 'NAND', 'NOT', 'AND'}
NON_NEGATABLE_SCOPES = ('if', 'else_if', 'else', 'while', 'switch', 'calc_true_if')

COMPACT_SUFFIXES = ('_trigger', '_condition', '_weight', '_score', '_mult', '_factor')
NON_COMPACT_SUFFIXES = ('potential', 'allow', 'effect')

BOM_ONLY_EXTENSIONS = {'.yml', '.yaml'}
