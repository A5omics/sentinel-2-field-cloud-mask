"""Compare whole-tile cloud cover with a local Sentinel-2 L2A scene classification."""
import argparse
import json
import re
from urllib.request import urlopen

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.warp import transform, transform_geom
from rasterio.windows import Window

CATALOG = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/"
BUCKET = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"
FIELD = {"type": "Polygon", "coordinates": [[
    [-120.2, 36.6], [-120.194, 36.602], [-120.193, 36.6], [-120.2, 36.6]
]]}
RENO = (-119.805, 39.515)  # longitude, latitude
EXAMPLES = [
    ("S2C_11SKD_20261219_0_L2A", RENO),
    ("S2C_11SKD_20261216_0_L2A", RENO),
    ("S2B_10SGF_20261221_1_L2A", FIELD),
    ("S2C_10SGF_20261216_0_L2A", FIELD),
]


def local_counts(src, site):
    """Count SCL classes in a WGS84 polygon or a 1 km square around a (lon, lat) tuple."""
    if src.res != (20, 20) or src.count != 1 or src.dtypes[0] != "uint8":
        raise ValueError("Expected a single 20 m SCL band")
    if isinstance(site, tuple):
        x, y = transform("EPSG:4326", src.crs, [site[0]], [site[1]])
        col, row = ~src.transform * (x[0], y[0])
        window = Window(round(col) - 25, round(row) - 25, 50, 50)
        polygon = None
    else:
        if site.get("type") != "Polygon":
            raise ValueError("Supply a GeoJSON Polygon geometry")
        polygon = transform_geom("EPSG:4326", src.crs, site)
        window = geometry_window(src, [polygon], boundless=True)

    if (window.width > 76 or window.height > 76 or window.col_off < 0
            or window.row_off < 0 or window.col_off + window.width > src.width
            or window.row_off + window.height > src.height):
        raise ValueError("Use a small field entirely within this tile")
    pixels = src.read([1], window=window, masked=False)[0]
    if polygon is not None:
        inside = geometry_mask([polygon], pixels.shape, src.window_transform(window),
                               all_touched=False, invert=True)
        pixels = pixels[inside]
    if not pixels.size or pixels.max() > 11:
        raise ValueError("No included cells or unexpected SCL class")
    return np.bincount(pixels.ravel(), minlength=12).tolist()


def summarize(counts, minimum=90):
    """Keep all included cells in the denominator, even class 0 (no data)."""
    if len(counts) != 12 or any(n < 0 for n in counts) or not sum(counts):
        raise ValueError("Expected 12 nonnegative class counts with at least one cell")
    if not 0 <= minimum <= 100:
        raise ValueError("Minimum must be between 0 and 100")
    clear, total = sum(counts[4:7]), sum(counts)
    share = clear * 100 / total
    return {"clear": clear, "total": total, "clear_pct": share,
            "passes": clear > 0 and share >= minimum}


def inspect_scene(item_id, site, minimum=90):
    """Read an Earth Search item and the local SCL window. No site sent to the catalog."""
    if not re.fullmatch(r"S2[A-Z]_[0-9]{2}[A-Z]{3}_[0-9]{8}_[0-9]+_L2A", item_id):
        raise ValueError("Use a Sentinel-2 L2A Earth Search item ID")
    with urlopen(CATALOG + item_id, timeout=20) as response:
        item = json.load(response)
    url = item["assets"]["scl"]["href"]
    if (item["id"] != item_id or not url.startswith(BUCKET)
            or not url.endswith("/" + item_id + "/SCL.tif")):
        raise ValueError("Unexpected catalog item or SCL source")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="20",
                      CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(url) as src:
            counts = local_counts(src, site)
    return {"id": item_id, "tile_cloud_pct": item["properties"]["eo:cloud_cover"],
            "class_counts": counts, **summarize(counts, minimum)}


def read_field(path):
    """Read one small local geometry, discarding Feature metadata before projection."""
    with open(path, "rb") as src:
        raw = src.read(65537)
    if len(raw) > 65536:
        raise ValueError("Use one GeoJSON field up to 64 KiB")
    obj = json.loads(raw)
    if isinstance(obj, dict) and obj.get("type") == "FeatureCollection":
        features = obj.get("features")
        if not isinstance(features, list) or len(features) != 1:
            raise ValueError("Select one Feature before running the check")
        obj = features[0]
    if isinstance(obj, dict) and obj.get("type") == "Feature":
        obj = obj.get("geometry")
    if not isinstance(obj, dict) or obj.get("type") != "Polygon":
        raise ValueError("Use one GeoJSON Polygon")
    rings = obj.get("coordinates")
    if not isinstance(rings, list) or len(rings) != 1:
        raise ValueError("Expected one exterior ring without holes")
    ring = rings[0]
    if not isinstance(ring, list) or not 4 <= len(ring) <= 33 or ring[0] != ring[-1]:
        raise ValueError("Close the ring and use 3 to 32 vertices")
    for pair in ring:
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(n) not in (int, float) for n in pair)
                or not (-180 <= pair[0] <= 180 and -90 <= pair[1] <= 90)):
            raise ValueError("Expected WGS84 longitude and latitude pairs")
    return {"type": "Polygon", "coordinates": rings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field", help="Local WGS84 GeoJSON file")
    parser.add_argument("--item", help="Earth Search Sentinel-2 L2A item ID")
    parser.add_argument("--minimum", type=float, help="Minimum clear percentage (default 90)")
    args = parser.parse_args()
    if any(x is not None for x in (args.field, args.item, args.minimum)):
        if not args.field or not args.item:
            parser.error("Supply --field and --item together")
        cutoff = 90 if args.minimum is None else args.minimum
        if not 0 <= cutoff <= 100:
            parser.error("Use a minimum from 0 to 100")
        try:
            result = inspect_scene(args.item, read_field(args.field), cutoff)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        result["minimum"] = cutoff
        result["source"] = CATALOG + args.item
        year = args.item.split("_")[2][:4]
        result["attribution"] = f"Contains modified Copernicus Sentinel data ({year})."
        print(json.dumps(result))
        return


    print("Earth Search item          tile cloud   local clear    clear %    >=90%")
    for scene, location in EXAMPLES:
        result = inspect_scene(scene, location)
        fraction = f"{result['clear']}/{result['total']}"
        decision = "pass" if result["passes"] else "skip"
        print(f"{scene:27} {result['tile_cloud_pct']:8.2f}%   {fraction:>11}   "
              f"{result['clear_pct']:7.2f}%    {decision}")
    print("Contains modified Copernicus Sentinel data (2026).")


if __name__ == "__main__":
    main()
