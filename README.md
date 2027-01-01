# Measure Sentinel-2 cloud cover inside a field with Python and Rasterio

A 20% tile cloud filter admitted a scene that covered an entire 1 km square near Reno in cloud. The same filter would have discarded a California scene where 143 of 174 cells in a small polygon qualified as clear.

This example reads the **20 m Sentinel-2 L2A scene classification layer (SCL)** directly from public Cloud Optimized GeoTIFFs. It compares four real observations. No key, account or download of an entire tile is needed.

**[Run the latest clear scene notebook](latest-clear-scene.ipynb)** · [Open in Colab](https://colab.research.google.com/github/A5omics/sentinel-2-field-cloud-mask/blob/main/latest-clear-scene.ipynb)

Change the field threshold from 80% to 65% and see when a tile filter costs ten days. The notebook replays five recorded California passes using only Python’s standard library. You can read the saved results on GitHub or run the notebook locally in Jupyter. The Rasterio example below reads the original pixels.

## Reproduce both cases

From a checkout of this repository, use a Python 3.12 virtual environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install rasterio==1.4.3 numpy==2.5.5
python -m unittest
python field_mask.py
```

| Site and acquisition (UTC) | Cloud across tile | Clear cells on site | Locally clear | Minimum 90% |
| --- | ---: | ---: | ---: | --- |
| [Reno, Dec 19](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_11SKD_20261219_0_L2A) | 19.11% | 0 / 2,500 | 0% | Skip |
| [Reno, Dec 16](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_11SKD_20261216_0_L2A) | 2.43% | 2,500 / 2,500 | 100% | Pass |
| [California, Dec 21](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_10SGF_20261221_1_L2A) | 53.10% | 0 / 174 | 0% | Skip |
| [California, Dec 16](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_10SGF_20261216_0_L2A) | 69.67% | 143 / 174 | 82.18% | Skip |

All four acquisitions are from December 2026. The dates are fixed so that the comparison remains reproducible as new scenes arrive. Public archives can move or change.

## Check your own GeoJSON field from the command line

With the environment above, try the California triangle at 80% clear.

```sh
python -c 'import json, field_mask; print(json.dumps(field_mask.FIELD))' > california.geojson
python field_mask.py --field california.geojson --item S2C_10SGF_20261216_0_L2A --minimum 80
```

The JSON result includes 143 clear cells out of 174, a true `passes` flag, class counts and the source link. Try 90 instead and the same scene fails. A completed check exits successfully in either case. Use `passes` for the decision.

For your own site, replace both the file and the item ID. Supply a valid WGS84 Polygon, Feature or one-feature FeatureCollection up to 64 KiB. Use one closed ring of 3–32 vertices without holes or self-intersections. Validate topology in your GIS first. The script drops properties and keeps the geometry local. The chosen scene must cover the field. If you need to find a date first, [try the recent scene search](#find-a-recent-pass).

## Change the field or the cutoff

Use a valid small GeoJSON Polygon geometry with longitude first. Choose an [Earth Search](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a) item covering the whole polygon. For a square, pass a `(longitude, latitude)` tuple and the example will snap the center to the nearest 20 m grid intersection.

```python
from field_mask import FIELD, inspect_scene, summarize

scene = inspect_scene("S2C_10SGF_20261216_0_L2A", FIELD)
counts = scene["class_counts"]
print(counts[10])                    # 31 thin cirrus cells
print(scene["passes"])               # False at 90%
print(summarize(counts, 80)["passes"])  # True, using the same pixels
```

At 90% you need 157 of 174 cells. Changing to 80% accepts a scene with gaps. It does nothing to remove clouds.

## How the mask works

1. Fetch the STAC item and read its tile-wide `eo:cloud_cover` and SCL asset link.
2. Transform the field into the raster's projection. Reject windows larger than 76 by 76 cells or extending outside the image. Rasterio fetches the [intersecting image blocks](https://rasterio.readthedocs.io/en/stable/topics/windowed-rw.html).
3. Select cells by pixel center with Rasterio's [geometry mask](https://rasterio.readthedocs.io/en/stable/api/rasterio.features.html#rasterio.features.geometry_mask). Keep no-data cells inside the boundary in the denominator.
4. Count [SCL classes](https://docs.sentinel-hub.com/api/latest/data/sentinel-2-l2a/) 4, 5 and 6 as clear (vegetation, non-vegetated land and water). Require at least one qualifying cell. Compare the counts before rounding.

Local clear and tile cloud measure different areas and classes. Shadows, snow, unclassified cells and missing data also reduce the local fraction. Water may be inappropriate for a crop-only analysis. Classification errors and mixed pixels can matter on narrow fields. Inspect the image before relying on it.

The script contacts Element 84 for item metadata and AWS for raster blocks. The requests can reveal the image and approximate area read. The script never calls SCL Scout.

## Find a recent pass

I built [SCL Scout](https://scl-scout.9f2rz92f8p.workers.dev/sentinel-2-cloud-mask?via=github) to run this screen across recent passes. The [demo](https://scl-scout.9f2rz92f8p.workers.dev/?via=github) accepts a point or small polygon without signup. The [API examples](https://scl-scout.9f2rz92f8p.workers.dev/docs?via=github#python) show how to check up to five passes in a 21-day window with one request. A live search can return different dates or no match.

Contains modified Copernicus Sentinel data (2026). Sources include [Element 84 Earth Search](https://earth-search.aws.element84.com/v1/) and [Sentinel-2 L2A COGs on AWS](https://registry.opendata.aws/sentinel-2-l2a-cogs/). [Copernicus data terms](https://cds.climate.copernicus.eu/licences/ec-sentinel). No endorsement is implied.
