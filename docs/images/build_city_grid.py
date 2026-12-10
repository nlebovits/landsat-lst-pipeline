"""Build docs/images/city_grid.webp and its poster, the animation on the homepage.

The animation is a 4 by 4 grid of city crops, and each cell cycles through
three cities. One cell at a time switches to its next city. Every cell uses one
color scale, stretched from the 2nd to the 98th percentile of all the crops.
Water and other nodata pixels take a flat gray.

Each crop frames a city's urban centre from the GHSL Urban Centre Database. A
point in `CITIES` picks the urban centre that contains it. The crop is that
polygon's bounding box, padded by PAD and squared on the ground, so each cell
shows a whole city at its own scale. A box wider than MAX_CROP_KM shrinks to
that size around the urban centre's centroid.

    Mwaniki, D., Kochulem, E., Githira, D., Carioli, A., Ehrlich, D.,
    Tommasi, P., Kemper, T., and Dijkstra, L. (2024). GHS-UCDB R2024A, GHS
    Urban Centre Database 2025. European Commission, Joint Research Centre.
    https://data.jrc.ec.europa.eu/dataset/1a338be6-7eaf-480c-9664-3a8ade88cbcd
    CC BY 4.0. This script uses only the polygon bounds and centroids, to
    frame each crop.

The script downloads the UCDB archive (264 MB) once and reads one small window
per city from the published COGs over HTTP. It caches both outside the
repository, so a second run reads nothing over the network.

    uv run --group docs python docs/images/build_city_grid.py

The animation is a looping WebP, so the page shows it in an `img` element with
no video controls.
"""

from __future__ import annotations

import math
import os
import random
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import geopandas as gpd
import matplotlib as mpl
import numpy as np
import rasterio
from shapely.geometry import Point
from PIL import Image, ImageDraw, ImageFont
from rasterio.enums import Resampling
from rasterio.errors import RasterioIOError
from rasterio.merge import merge

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"
COLLECTION_DIR = HERE.parents[1] / "catalog" / "lst-p95-2021-2025"
OUT_ANIMATION = HERE / "city_grid.webp"
OUT_POSTER = HERE / "city_grid.jpg"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "lst-docs"
BASE_URL = "https://data.source.coop/nlebovits/landsat-lst/lst-p95-2021-2025"
UCDB_URL = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_UCDB_GLOBE_R2024A/"
    "GHS_UCDB_GLOBE_R2024A/V1-2/GHS_UCDB_GLOBE_R2024A_V1_2.zip"
)
UCDB_ZIP = CACHE / "ghsl" / "GHS_UCDB_GLOBE_R2024A_V1_2.zip"
UCDB_LAYER = "GHSL_UCDB_THEME_GENERAL_CHARACTERISTICS_GLOBE_R2024A"

# A point inside each city, as latitude and longitude in degrees. The point
# only picks the urban centre, so it need not be the city center.
CITIES: dict[str, tuple[float, float]] = {
    "Cairo": (30.044, 31.236),
    "Lagos": (6.55, 3.35),
    "Nairobi": (-1.286, 36.817),
    "Kinshasa": (-4.36, 15.31),
    "Johannesburg": (-26.204, 28.047),
    "Casablanca": (33.56, -7.58),
    "Addis Ababa": (9.03, 38.74),
    "Khartoum": (15.59, 32.53),
    "Bamako": (12.64, -8.00),
    "Kano": (12.00, 8.52),
    "Delhi": (28.61, 77.21),
    "Mumbai": (19.07, 72.88),
    "Dhaka": (23.81, 90.41),
    "Karachi": (24.86, 67.01),
    "Tehran": (35.69, 51.39),
    "Riyadh": (24.71, 46.68),
    "Dubai": (25.20, 55.27),
    "Baghdad": (33.31, 44.37),
    "Beijing": (39.90, 116.40),
    "Shanghai": (31.23, 121.47),
    "Tokyo": (35.69, 139.70),
    "Seoul": (37.57, 126.98),
    "Bangkok": (13.76, 100.50),
    "Jakarta": (-6.20, 106.85),
    "Manila": (14.62, 121.02),
    "Tashkent": (41.30, 69.24),
    "Lahore": (31.55, 74.34),
    "London": (51.51, -0.13),
    "Paris": (48.86, 2.35),
    "Madrid": (40.42, -3.70),
    "Rome": (41.90, 12.50),
    "Berlin": (52.52, 13.40),
    "Ankara": (39.93, 32.86),
    "Athens": (37.98, 23.73),
    "Moscow": (55.76, 37.62),
    "Phoenix": (33.45, -112.07),
    "Los Angeles": (34.05, -118.24),
    "Mexico City": (19.43, -99.13),
    "Chicago": (41.85, -87.70),
    "New York": (40.73, -73.94),
    "Lima": (-12.05, -77.04),
    "Bogotá": (4.71, -74.07),
    "São Paulo": (-23.55, -46.63),
    "Buenos Aires": (-34.61, -58.44),
    "Santiago": (-33.45, -70.67),
    "Córdoba": (-31.42, -64.18),
    "Sydney": (-33.87, 151.10),
    "Perth": (-31.95, 115.86),
}

GRID = 4
PER_CELL = 3
PAD = 0.1
MAX_CROP_KM = 50.0
# The page shows the grid about 550 px wide. 800 px keeps it sharp on a
# high-density screen, and the labels stay legible at that scale.
CELL_PX = 196
GAP_PX = 6
LABEL_FONT_PX = 18
SECONDS_PER_CITY = 6.0
SEED = 7
WEBP_QUALITY = 70

PAPER = (250, 250, 249)  # `paper` in docs/_brand.yml
INK = (12, 14, 17)  # `ink` in docs/_brand.yml
NODATA_RGB = (222, 221, 217)
# Catches a failed read or a missing tile. A squared box around a coastal city
# holds open sea, and MEASURED, Casablanca's is 43 percent nodata.
MAX_NODATA_SHARE = 0.5


def tile_name(north: int, west: int) -> str:
    """Return the tile ID for a tile's north and west edges in degrees."""
    ns = "N" if north >= 0 else "S"
    ew = "E" if west >= 0 else "W"
    return f"{ns}{abs(north):02d}{ew}{abs(west):03d}"


Bounds = tuple[float, float, float, float]


class UrbanCentre(NamedTuple):
    """A UCDB urban centre: its bounds and its centroid, in degrees."""

    bounds: Bounds
    lat: float
    lon: float


def urban_centres() -> dict[str, UrbanCentre]:
    """Return the UCDB urban centre that contains each point in CITIES."""
    if not UCDB_ZIP.exists():
        UCDB_ZIP.parent.mkdir(parents=True, exist_ok=True)
        partial = UCDB_ZIP.with_suffix(".part")
        urllib.request.urlretrieve(UCDB_URL, partial)
        partial.rename(UCDB_ZIP)
    gpkg = f"/vsizip/{UCDB_ZIP}/GHS_UCDB_GLOBE_R2024A.gpkg"
    polygons = gpd.read_file(gpkg, layer=UCDB_LAYER, columns=["ID_UC_G0"])
    polygons = polygons.to_crs(4326)
    # The centroid layer's GC_UCC_LON_2025 and GC_UCC_LAT_2025 fields hold
    # Mollweide metres despite their names, so the point geometry gives degrees.
    centroids = gpd.read_file(gpkg, layer="UC_centroids", columns=["ID_UC_G0"])
    centroids = centroids.to_crs(4326).set_index("ID_UC_G0").geometry
    points = gpd.GeoDataFrame(
        {"city": list(CITIES)},
        geometry=[Point(lon, lat) for lat, lon in CITIES.values()],
        crs=4326,
    )
    joined = gpd.sjoin(points, polygons, how="left", predicate="within")
    missing = joined.loc[joined["index_right"].isna(), "city"].tolist()
    assert not missing, f"points outside every urban centre: {missing}"
    assert joined["city"].is_unique, "a point falls in two urban centres"
    centres = {}
    for row in joined.itertuples():
        centroid = centroids.loc[row.ID_UC_G0]
        centres[row.city] = UrbanCentre(
            bounds=tuple(polygons.geometry[int(row.index_right)].bounds),
            lat=centroid.y,
            lon=centroid.x,
        )
    return centres


def crop_bounds(centre: UrbanCentre) -> Bounds:
    """Return a square on the ground that frames an urban centre.

    The square is the polygon's bounding box, padded by PAD. A box wider than
    MAX_CROP_KM shrinks to that size around the UCDB centroid. Sprawling
    centres reach far along suburbs and corridors: MEASURED, New York's padded
    box is 139 km and Dhaka's 192 km, too wide to show either city's form.
    """
    west, south, east, north = centre.bounds
    lat = (south + north) / 2
    lon = (west + east) / 2
    width_km = (east - west) * 111.32 * math.cos(math.radians(lat))
    height_km = (north - south) * 111.32
    side_km = max(width_km, height_km) * (1 + PAD)
    if side_km > MAX_CROP_KM:
        side_km, lat, lon = MAX_CROP_KM, centre.lat, centre.lon
    half_lat = side_km / 2 / 111.32
    half_lon = half_lat / math.cos(math.radians(lat))
    return lon - half_lon, lat - half_lat, lon + half_lon, lat + half_lat


def tiles_for(bounds: Bounds) -> list[str]:
    """Return the IDs of every 5-degree tile that the bounds touch."""
    west, south, east, north = bounds
    names = []
    for tile_west in range(math.floor(west / 5) * 5, math.ceil(east / 5) * 5, 5):
        for tile_south in range(math.floor(south / 5) * 5, math.ceil(north / 5) * 5, 5):
            names.append(tile_name(tile_south + 5, tile_west))
    return names


def read_city(name: str, bounds: Bounds, attempts: int = 4) -> np.ndarray:
    """Return a CELL_PX square of degrees Celsius over bounds, NaN for nodata."""
    key = "_".join(f"{b:.4f}" for b in bounds)
    path = CACHE / "city-crops" / f"{name}-{key}-{CELL_PX}px.npy"
    if path.exists():
        return np.load(path)
    res = ((bounds[2] - bounds[0]) / CELL_PX, (bounds[3] - bounds[1]) / CELL_PX)
    # A tile with no land has no file, so the catalog decides which exist.
    tiles = [t for t in tiles_for(bounds) if (COLLECTION_DIR / t).is_dir()]
    assert tiles, f"no published tile under {name}"
    urls = [f"{BASE_URL}/{tile}/lst_p95.tif" for tile in tiles]
    for attempt in range(attempts):
        try:
            sources = [rasterio.open(url) for url in urls]
            try:
                mosaic, _ = merge(
                    sources,
                    bounds=bounds,
                    res=res,
                    nodata=0,
                    resampling=Resampling.average,
                )
                scale, offset = sources[0].scales[0], sources[0].offsets[0]
            finally:
                for source in sources:
                    source.close()
            break
        except RasterioIOError:
            if attempt == attempts - 1:
                raise
    dn = mosaic[0, :CELL_PX, :CELL_PX]
    assert dn.shape == (CELL_PX, CELL_PX), (name, dn.shape)
    celsius = np.where(dn == 0, np.nan, dn * scale + offset).astype("float32")
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, celsius)
    return celsius


def color(celsius: np.ndarray, low: float, high: float) -> np.ndarray:
    """Return an RGB array in magma, with nodata in NODATA_RGB."""
    scaled = np.clip((celsius - low) / (high - low), 0, 1)
    rgb = mpl.colormaps["magma"](np.nan_to_num(scaled), bytes=True)[..., :3]
    rgb[np.isnan(celsius)] = NODATA_RGB
    return rgb


def label(cell: Image.Image, text: str, font: ImageFont.FreeTypeFont) -> None:
    """Write a city name in the lower-left corner on a dark pill."""
    draw = ImageDraw.Draw(cell, "RGBA")
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    pad_x, pad_y, margin = 6, 4, 8
    x0 = margin
    y1 = CELL_PX - margin
    y0 = y1 - (bottom - top) - 2 * pad_y
    x1 = x0 + (right - left) + 2 * pad_x
    draw.rounded_rectangle((x0, y0, x1, y1), radius=4, fill=(*INK, 170))
    draw.text((x0 + pad_x - left, y0 + pad_y - top), text, font=font, fill="white")


def main() -> None:
    names = list(CITIES)
    assert len(names) == GRID * GRID * PER_CELL, len(names)
    boxes = {n: crop_bounds(c) for n, c in urban_centres().items()}
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        with ThreadPoolExecutor(max_workers=8) as pool:
            reads = pool.map(read_city, names, [boxes[n] for n in names])
            crops = dict(zip(names, reads, strict=True))

    sparse = {n: float(np.isnan(c).mean()) for n, c in crops.items()}
    too_sparse = {n: s for n, s in sparse.items() if s > MAX_NODATA_SHARE}
    assert not too_sparse, f"crops with too much nodata: {too_sparse}"

    values = np.concatenate([c[~np.isnan(c)] for c in crops.values()])
    low, high = (float(v) for v in np.percentile(values, [2, 98]))

    label_font = ImageFont.truetype(
        str(FONTS / "IBMPlexSans-SemiBold.ttf"), LABEL_FONT_PX
    )
    cells: dict[str, np.ndarray] = {}
    for name, crop in crops.items():
        cell = Image.fromarray(color(crop, low, high))
        label(cell, name, label_font)
        cells[name] = np.asarray(cell)

    count = GRID * GRID
    rng = random.Random(SEED)
    order = names[:]
    rng.shuffle(order)
    playlists = [order[i::count] for i in range(count)]
    # One cell switches at a time, in a shuffled order, so each cell changes
    # city every SECONDS_PER_CITY and the switches spread evenly across it.
    switch_order = list(range(count))
    rng.shuffle(switch_order)

    side = GRID * CELL_PX + (GRID - 1) * GAP_PX
    base_rgb = np.asarray(Image.new("RGB", (side, side), PAPER)).copy()

    def frame(slots: list[int]) -> Image.Image:
        """Return the grid with each cell showing the city at its slot."""
        rgb = base_rgb.copy()
        for index, slot in enumerate(slots):
            row, col = divmod(index, GRID)
            y = row * (CELL_PX + GAP_PX)
            x = col * (CELL_PX + GAP_PX)
            rgb[y : y + CELL_PX, x : x + CELL_PX] = cells[playlists[index][slot]]
        return Image.fromarray(rgb)

    # Hard cuts, not crossfades. The WebP encoder stores only the region that
    # changed since the previous frame, so a cut costs one cell. MEASURED, a
    # 0.4 s crossfade at 12 frames per second wrote 1993 KB against 429 KB
    # for cuts, and the repository rejects files over 500 KB.
    slots = [0] * count
    images = []
    for event in range(count * PER_CELL):
        images.append(frame(slots))
        cell = switch_order[event % count]
        slots[cell] = (slots[cell] + 1) % PER_CELL
    # After every cell has advanced PER_CELL times, the grid is back at frame 0,
    # so the loop has no seam.
    assert slots == [0] * count

    # The poster is the first frame. Visitors who ask for reduced motion see
    # only the poster.
    images[0].save(OUT_POSTER, quality=80, optimize=True)

    step_ms = SECONDS_PER_CITY * 1000 / count
    durations = [
        round((i + 1) * step_ms) - round(i * step_ms) for i in range(len(images))
    ]
    images[0].save(
        OUT_ANIMATION,
        save_all=True,
        append_images=images[1:],
        duration=durations,
        loop=0,
        quality=WEBP_QUALITY,
        method=6,
        minimize_size=True,
    )

    print(f"{len(names)} cities, scale {low:.1f} to {high:.1f} C, {side}x{side}")
    for path in (OUT_ANIMATION, OUT_POSTER):
        print(f"{path.name}: {path.stat().st_size / 1024:.0f} KB")
    print("nodata share, highest first:")
    for name, share in sorted(sparse.items(), key=lambda kv: -kv[1])[:6]:
        print(f"  {name}: {share:.2f}")


if __name__ == "__main__":
    main()
