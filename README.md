<!-- Generated from docs/index.qmd by .github/scripts/build_readme.py. Edit those and run the script. -->

# Landsat LST P95 composites (2021–2025)

[![CI](https://github.com/nlebovits/landsat-lst-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/nlebovits/landsat-lst-pipeline/actions/workflows/ci.yml)
[![Docs](https://github.com/nlebovits/landsat-lst-pipeline/actions/workflows/docs.yml/badge.svg)](https://github.com/nlebovits/landsat-lst-pipeline/actions/workflows/docs.yml)
[![Code license: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue.svg)](./LICENSE)
[![Data license: CC0-1.0](https://img.shields.io/badge/data-CC0--1.0-lightgrey.svg)](https://creativecommons.org/publicdomain/zero/1.0/)
[![Docs license: CC-BY-4.0](https://img.shields.io/badge/docs-CC--BY--4.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Data on Source Cooperative](https://img.shields.io/badge/data-Source%20Cooperative-orange.svg)](https://source.coop/nlebovits/landsat-lst)

[Docs](https://nlebovits.github.io/landsat-lst-pipeline/) | [Quickstart](https://nlebovits.github.io/landsat-lst-pipeline/quickstart.html) | [Tutorial](https://nlebovits.github.io/landsat-lst-pipeline/tutorials/pergamino.html)

This dataset maps the 95th-percentile Landsat 8 and 9 land surface temperature from 2021 to 2025, at 30 m, for all land between 60° S and 60° N.
It is a decision support tool for cities that have no other local heat data, and it works best to compare areas within one city.
It records the temperature of the ground, roofs, and roads, not the heat that people feel, and it does not measure heat risk to people.

<!-- vale off -->

This repository contains processing code and metadata for scene-normalized 95th-percentile land surface temperature composites derived from [Landsat 8/9](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature) observations from 2021–2025 and published on [Source Cooperative](https://source.coop/). The composites show persistent spatial patterns in extreme surface heat while reducing artifacts caused by scene-level atmospheric differences and Landsat's orbital sampling geometry. Values are expressed in degrees Celsius but should not be interpreted as the unmodified 95th percentile of observed temperatures.

<!-- vale on -->

<!-- vale off -->
<figure class="figure" style="width: 65%; margin: 1.5rem auto;">
<picture>
  <!-- Visitors who ask for reduced motion get the still first frame. -->
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/city_grid.jpg">
  <img src="docs/images/city_grid.webp" width="802" height="802"
    style="width: 100%; height: auto; display: block;"
    alt="Grid of 16 city maps of 95th-percentile land surface temperature. Each map cycles through three of 48 cities on six continents, on one shared color scale.">
</picture>
</figure>
<!-- vale on -->

## Get the data

[Source Cooperative](https://source.coop/nlebovits/landsat-lst) hosts the composites as cloud-optimized GeoTIFFs, in tiles of 5° by 5°.
Each tile has two files: `lst_p95` holds the temperature in degrees Celsius, and `qa_count` holds the number of valid observations behind each pixel for each calendar month.
A cloud-optimized GeoTIFF lets you read a small area over HTTP without downloading the whole tile, and the [quickstart](https://nlebovits.github.io/landsat-lst-pipeline/quickstart.html) shows how to do that in Python.
To look at the data before you download it, open the [web map](https://sensable-heat.vercel.app/).

## Podcast episode

[![Fit for Purpose: Building Global Heat Data for Local Planning](https://img.youtube.com/vi/nlRk-m1o8qw/hqdefault.jpg)](https://www.youtube.com/watch?v=nlRk-m1o8qw)

## Cite

If you use the composites, cite the dataset:

> Lebovits, N., & Wesley, E. (2026). *Landsat LST P95 composites (2021–2025)* [Data set]. Source Cooperative. <https://source.coop/nlebovits/landsat-lst>

```bibtex
@misc{lebovits2026landsat,
  author    = {Lebovits, Nissim and Wesley, Elizabeth},
  title     = {Landsat {LST} {P95} composites (2021--2025)},
  year      = {2026},
  publisher = {Source Cooperative},
  url       = {https://source.coop/nlebovits/landsat-lst}
}
```
