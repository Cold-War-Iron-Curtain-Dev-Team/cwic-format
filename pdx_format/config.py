"""Formatting configuration."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class FormatConfig:
    no_compact: bool = False
    compact_limit: int = 3
    compact_max_chars: int = 120
    block_spacing: int = 1
    # None keeps each file's BOM as it is; True adds one, False removes it.
    add_bom: Optional[bool] = None
