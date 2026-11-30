"""Token stream to AST parser: the shared parser in pdx_format._shared.script_parser,
kept importable from here. That module documents the node format."""
from ._shared.script_parser import MisnestedBracesError, parse  # noqa: F401
