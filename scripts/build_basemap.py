"""Build dashboard/basemap.js: rivers, lakes and the city limit behind the station map.

Run once, not part of the pipeline:  pip install shapely  then  python scripts/build_basemap.py

The shapes come from Overture Maps, which takes them from OpenStreetMap (ODbL 1.0). Each file
there is split into blocks sorted by place, so only the few blocks near a city are downloaded.
Coordinates are written in kilometres from the top left corner of each map.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from math import cos, radians

import pyarrow.parquet as pq
import s3fs
import shapely
from shapely import wkb
from shapely.geometry import box

from vnair.config import ROOT

RELEASE = "overturemaps-us-west-2/release/2026-12-16.0"
# West, south, east, north; the smallest lake or river part worth drawing, in km²; and how far,
# in degrees, a simplified line may be from the real one.
MAPS = {
    "Hanoi": ((105.50, 20.68, 106.02, 21.31), 0.4, 0.0009),
    "Ho Chi Minh City": ((106.58, 10.715, 106.80, 10.865), 0.05, 0.0003),
}
LIMITS = {"Hanoi": "Thành phố Hà Nội"}
KM_PER_DEGREE = 111.32
filesystem = s3fs.S3FileSystem(anon=True, client_kwargs={"region_name": "us-west-2"})


def blocks_near(path: str, area: tuple) -> list[int]:
    """Row groups whose bounding box touches the area, from the file's footer alone."""
    metadata = pq.ParquetFile(filesystem.open(path)).metadata
    columns = {metadata.schema.column(i).path: i for i in range(metadata.num_columns)}
    west, south, east, north = area
    found = []
    for index in range(metadata.num_row_groups):
        group = metadata.row_group(index)
        edge = {name: group.column(columns[f"bbox.{name}"]).statistics
                for name in ("xmin", "xmax", "ymin", "ymax")}
        if (edge["xmin"].min <= east and edge["xmax"].max >= west
                and edge["ymin"].min <= north and edge["ymax"].max >= south):
            found.append(index)
    return found


def shapes(kind: str, area: tuple) -> list[dict]:
    paths = [p for p in filesystem.ls(f"{RELEASE}/{kind}") if p.endswith(".parquet")]

    def read(path: str) -> list[dict]:
        blocks = blocks_near(path, area)
        if not blocks:
            return []
        columns = ["geometry", "subtype", "class", "names"]
        file = pq.ParquetFile(filesystem.open(path, block_size=2**23))
        return file.read_row_groups(blocks, columns=columns).to_pylist()

    with ThreadPoolExecutor(8) as pool:
        return [
            row | {"geometry": shape}
            for rows in pool.map(read, paths) for row in rows
            if (shape := wkb.loads(row["geometry"])).intersects(box(*area))
        ]


def to_path(shape, area: tuple) -> str:
    """SVG path in kilometres, rounded to 10 m."""
    west, south, _, north = area
    stretch = cos(radians((south + north) / 2))
    parts = []
    for part in shapely.get_parts(shape):
        rings = [part.exterior, *part.interiors] if part.geom_type == "Polygon" else [part]
        for ring in rings:
            points = [
                f"{(x - west) * stretch * KM_PER_DEGREE:.2f} {(north - y) * KM_PER_DEGREE:.2f}"
                for x, y in ring.coords
            ]
            parts.append("M" + "L".join(points) + ("Z" if ring.is_ring else ""))
    return "".join(parts)


def build(city: str, area: tuple, smallest: float, tolerance: float) -> dict:
    frame = box(*area)
    stretch = cos(radians((area[1] + area[3]) / 2))
    km2 = stretch * KM_PER_DEGREE**2
    water = [
        row["geometry"].buffer(0)
        for row in shapes("theme=base/type=water", area)
        if row["geometry"].geom_type.endswith("Polygon") and row["class"] != "swimming_pool"
    ]
    merged = shapely.union_all(water).intersection(frame)
    large = [p for p in shapely.get_parts(merged) if p.area * km2 >= smallest]
    result = {
        "west": area[0], "north": area[3],
        "width": round((area[2] - area[0]) * stretch * KM_PER_DEGREE, 2),
        "height": round((area[3] - area[1]) * KM_PER_DEGREE, 2),
        "water": to_path(shapely.union_all(large).simplify(tolerance), area),
    }
    if city in LIMITS:
        [limit] = [
            row["geometry"] for row in shapes("theme=divisions/type=division_area", area)
            if row["subtype"] == "region" and row["class"] == "land"
            and row["names"]["primary"] == LIMITS[city]
        ]
        edge = limit.simplify(tolerance).boundary.intersection(frame)
        result["limit"] = to_path(edge, area)
        result["land"] = to_path(limit.intersection(frame).simplify(tolerance), area)
    return result


if __name__ == "__main__":
    maps = {city: build(city, *settings) for city, settings in MAPS.items()}
    text = json.dumps(maps, ensure_ascii=False, separators=(",", ":"))
    (ROOT / "dashboard" / "basemap.js").write_text(
        "// Made by scripts/build_basemap.py from Overture Maps data.\n"
        "// © OpenStreetMap contributors, Overture Maps Foundation. Licence: ODbL 1.0.\n"
        f"window.BASEMAP = {text};\n", encoding="utf-8",
    )
