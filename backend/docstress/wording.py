"""Small helpers for the sentences DocStress prints."""

from __future__ import annotations


def count(n: int, noun: str, plural: str | None = None) -> str:
    """ "1 test", "3 tests"; give the plural when it is not the noun plus "s"."""
    return f"{n} {noun if n == 1 else plural or noun + 's'}"
