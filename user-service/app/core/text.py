"""Clean-up of free text before it is stored."""


def collapse_spaces(value: str) -> str:
    """Trims the value and turns every run of whitespace into one space."""
    return " ".join(value.split())


def blank_to_none(value: str | None) -> str | None:
    return (value or "").strip() or None
