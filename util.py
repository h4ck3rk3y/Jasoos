"""Utility helpers for formatting API response data."""

_NO_HYPHEN_REPLACE = {"current_file"}
_NO_CAPITALIZE = {"commit", "commitid", "status"}


def clean_str(value: str, key: str = "default") -> str:
    """Lightly clean a string value for display."""
    if not value:
        return value
    if key not in _NO_HYPHEN_REPLACE:
        value = value.replace("-", " ")
    if key not in _NO_CAPITALIZE:
        value = value[0].upper() + value[1:]
    return value


def clean_arr(data: list) -> None:
    """Recursively clean all string values in a list."""
    for index, value in enumerate(data):
        if isinstance(value, str):
            data[index] = clean_str(value)
        elif isinstance(value, dict):
            clean_dict(value)
        elif isinstance(value, list):
            clean_arr(value)


def clean_dict(data: dict) -> None:
    """Recursively clean all string values in a dict."""
    for key, value in data.items():
        if isinstance(value, dict):
            clean_dict(value)
        elif isinstance(value, str):
            data[key] = clean_str(value, key)
        elif isinstance(value, list):
            clean_arr(value)
