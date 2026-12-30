"""Read and write the result files in reports/."""

import json
import math

from .config import REPORTS_DIR


def tidy(value, digits: int = 4):
    """Round floats, so a rerun on the same data gives the same file. NaN becomes null."""
    if isinstance(value, dict):
        return {key: tidy(item, digits) for key, item in value.items()}
    if isinstance(value, list):
        return [tidy(item, digits) for item in value]
    if isinstance(value, float):
        return round(value, digits) if math.isfinite(value) else None
    return value


def write(name: str, data: dict) -> None:
    REPORTS_DIR.mkdir(exist_ok=True)
    text = json.dumps(tidy(data), indent=2, ensure_ascii=False, default=str)
    (REPORTS_DIR / f"{name}.json").write_text(text + "\n", encoding="utf-8")


def read(name: str) -> dict:
    return json.loads((REPORTS_DIR / f"{name}.json").read_text(encoding="utf-8"))
