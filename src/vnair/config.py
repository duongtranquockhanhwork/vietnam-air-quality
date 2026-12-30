"""Project paths and the station/city list from config/sources.toml."""

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "sources.toml"
DB_PATH = ROOT / "data" / "vnair.duckdb"
REPORTS_DIR = ROOT / "reports"
DASHBOARD_DATA = ROOT / "dashboard" / "data.js"
TIMEZONE = "Asia/Ho_Chi_Minh"


@dataclass(frozen=True)
class Station:
    id: int
    name: str
    name_vi: str
    city: str
    kind: str
    valid_from: date | None = None


@dataclass(frozen=True)
class City:
    name: str
    name_vi: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Sources:
    stations: list[Station]
    cities: list[City]


def load_sources(path: Path = CONFIG_PATH) -> Sources:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    sources = Sources(
        stations=[Station(**row) for row in raw["station"]],
        cities=[City(**row) for row in raw["city"]],
    )
    ids = [s.id for s in sources.stations]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate station id in config")
    unknown = {s.city for s in sources.stations} - {c.name for c in sources.cities}
    if unknown:
        raise ValueError(f"Stations refer to cities that are not configured: {sorted(unknown)}")
    return sources
