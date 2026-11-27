from datetime import datetime


def format_timestamp(value: datetime | None) -> str:
    if value is None:
        return "Unknown date"
    return value.strftime("%d %b %Y · %I:%M:%S %p")
