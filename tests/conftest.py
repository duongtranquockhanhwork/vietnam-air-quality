import pandas as pd
import pytest

from vnair import db
from vnair.config import City, Sources, Station

SOURCES = Sources(
    stations=[
        Station(1, "Monitor", "Máy đo", "Hanoi", "reference"),
        Station(2, "Moved", "Đã dời", "Hanoi", "community", pd.Timestamp("2025-01-10").date()),
        Station(3, "Third", "Thứ ba", "Hanoi", "network"),
        Station(4, "Fourth", "Thứ tư", "Hanoi", "network"),
    ],
    cities=[City("Hanoi", "Hà Nội", 21.03, 105.85)],
)


@pytest.fixture
def con():
    connection = db.connect(":memory:")
    db.load_dimensions(connection, SOURCES)
    yield connection
    connection.close()


@pytest.fixture
def add_readings(con):
    """Insert readings; `start` is the local end of the first hour, as in the archive."""

    def add(values, station=1, start="2025-01-20 01:00", freq="h"):
        frame = pd.DataFrame({
            "location_id": station, "location_name": "x",
            "measured_at": pd.date_range(
                start, periods=len(values), freq=freq, tz="Asia/Ho_Chi_Minh"
            ),
            "lat": 21.0, "lon": 105.8, "units": "µg/m³",
            "value": pd.Series(values, dtype="float64"), "source_key": "test",
        })
        con.register("frame", frame)
        con.execute("INSERT INTO raw_measurement BY NAME SELECT * FROM frame")
        con.unregister("frame")

    return add
