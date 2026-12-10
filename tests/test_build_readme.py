"""`.github/scripts/build_readme.py` turns the docs homepage into README.md."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "build_readme.py"

_spec = importlib.util.spec_from_file_location("build_readme", SCRIPT)
assert _spec and _spec.loader
build = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = build
_spec.loader.exec_module(build)

SITE = build.SITE_URL


def page(body: str, title: str = "T") -> str:
    return f"---\ntitle: {title}\ntoc: false\n---\n\n{body}"


def body_of(readme: str) -> str:
    """README.md without the notice, the title, and the header."""
    return readme.split(build.HEADER, 1)[1].strip()


def test_readme_matches_the_homepage():
    """Run `python3 .github/scripts/build_readme.py` when this fails."""
    built = build.convert(build.SOURCE.read_text(encoding="utf-8"))
    assert (ROOT / "README.md").read_text(encoding="utf-8") == built


def test_the_readme_opens_with_the_title_and_the_header():
    readme = build.convert(page("Text.\n", title='"Landsat LST"'))
    assert readme.startswith(f"{build.NOTICE}\n\n# Landsat LST\n\n{build.HEADER}")


@pytest.mark.parametrize(
    ("target", "image", "expected"),
    [
        ("quickstart.qmd", False, f"{SITE}quickstart.html"),
        ("/about/methods.qmd#steps", False, f"{SITE}about/methods.html#steps"),
        ("examples/index.qmd", False, f"{SITE}examples/"),
        ("index.qmd", False, SITE),
        ("images/overview.png", True, "docs/images/overview.png"),
        ("/images/a.jpg", False, "docs/images/a.jpg"),
        ("https://source.coop/x", False, "https://source.coop/x"),
        ("#cite", False, "#cite"),
        ("./LICENSE", False, "./LICENSE"),
    ],
)
def test_a_site_link_resolves_from_the_repository_root(target, image, expected):
    assert build.site_target(target, image) == expected


def test_links_and_images_in_the_body_are_rewritten():
    readme = build.convert(
        page("See [the guide](quickstart.qmd).\n\n![](images/a.png)\n")
    )
    assert f"[the guide]({SITE}quickstart.html)" in readme
    assert "![](docs/images/a.png)" in readme


def test_an_include_brings_its_file_without_the_repeated_title():
    """`docs/_readme/intro.md` opens with the title, as on the site."""
    title = "Landsat LST P95 composites (2021–2025)"
    readme = build.convert(page("{{< include /_readme/intro.md >}}\n", title=title))
    assert readme.count(f"# {title}") == 1
    assert "This repository contains processing code" in readme


def test_a_youtube_video_becomes_a_linked_thumbnail():
    url = "https://www.youtube.com/watch?v=nlRk-m1o8qw"
    readme = build.convert(page(f'{{{{< video {url} title="Talk" >}}}}\n'))
    assert body_of(readme) == (
        f"[![Talk](https://img.youtube.com/vi/nlRk-m1o8qw/hqdefault.jpg)]({url})"
    )


def test_a_raw_html_block_keeps_its_html_with_root_relative_images():
    html = '<picture>\n<source srcset="images/a.jpg">\n<img src="images/a.webp">\n</picture>\n'
    readme = build.convert(page(f"```{{=html}}\n{html}```\n"))
    assert 'srcset="docs/images/a.jpg"' in readme
    assert 'src="docs/images/a.webp"' in readme
    assert "{=html}" not in readme
    # Vale skips the fenced block in the source, and the markers keep it so.
    assert '<!-- vale off -->\n<div align="center">\n<picture>' in readme
    assert "</picture>\n</div>\n<!-- vale on -->" in readme


def test_a_raw_html_image_shows_smaller_on_github():
    html = '<img src="images/a.webp" width="600" height="600">\n'
    readme = build.convert(page(f"```{{=html}}\n{html}```\n"))
    side = round(600 * build.HTML_SCALE)
    assert f'width="{side}" height="{side}"' in readme


def test_quarto_attributes_leave_headings_and_images():
    source = '# Big {.title .unnumbered}\n\n![](images/a.png){fig-alt="A map."}\n'
    readme = body_of(build.convert(page(source)))
    assert readme.splitlines()[0] == "# Big"
    assert "![A map.](docs/images/a.png)" in readme


@pytest.mark.parametrize(
    "source",
    [
        "::: callout-note\nHi\n:::\n",
        "{{< pagebreak >}}\n",
        "{{< video https://vimeo.com/1 >}}\n",
    ],
)
def test_quarto_syntax_with_no_github_form_stops_the_build(source):
    with pytest.raises(ValueError):
        build.convert(page(source))
