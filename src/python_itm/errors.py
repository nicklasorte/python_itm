"""ItmError: raised for every NTIA error return, with the NTIA code."""

from __future__ import annotations

from .constants import ERROR_MESSAGES


class ItmError(ValueError):
    """An ITM error.

    Attributes:
        code: the NTIA error code (an int, 1000 to 1022), or a string for
            errors that python_itm adds, such as ``"python:NonFiniteInput"``.
        warnings: NTIA warning bits set before the error was found.
        link: the 0-based link index in a batch call, or None.
    """

    def __init__(self, code, message: str | None = None, warnings: int = 0, link: int | None = None):
        self.code = code
        self.warnings = warnings
        self.link = link
        text = message or ERROR_MESSAGES.get(code, "ITM error")
        prefix = f"Link {link}: " if link is not None else ""
        super().__init__(f"{prefix}ITM error {code}: {text}")
