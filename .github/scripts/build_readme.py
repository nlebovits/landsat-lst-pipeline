"""Build README.md from the docs homepage.

    python3 .github/scripts/build_readme.py          # write README.md
    python3 .github/scripts/build_readme.py --check  # fail if README.md is stale

README.md is `docs/index.qmd` converted for GitHub, under a header of badges
and three links into the docs. Edit the homepage, or `HEADER` below, and run
this script. Never edit README.md by hand: the pre-commit hook and
`tests/test_build_readme.py` fail when it differs from what this script writes.

GitHub renders Markdown and a subset of HTML, and runs none of Quarto. The
conversion handles each piece of Quarto syntax the homepage uses:

- `{{< include path >}}` becomes the included file. A level-1 heading that
  repeats the page title goes, as `docs/_drop_title.lua` removes it on the site.
- `{{< video url title="..." >}}` becomes `docs/images/youtube-<id>.jpg`,
  linked to the video. GitHub strips the `iframe` an embed needs, and the
  still carries a play button. `docs/images/build_video_thumbnail.py` makes
  it.
- A ```` ```{=html} ```` block becomes its HTML, centered and between Vale
  markers. Image paths become relative to the repository root, `style`
  attributes go, and each `width` and `height` scales by `HTML_SCALE`. GitHub
  keeps part of a `style`, and the site's `width: 100%` overrode the `width`
  attribute. A `<picture>` becomes its
  `<img>`: GitHub wraps a picture in an element that stretches the image to
  the full column, whatever its `width` says.
- A link to a page of the site becomes its published URL. A link to any other
  file under `docs/` becomes a path from the repository root.
- A `{...}` attribute block after a heading goes, and an image's `fig-alt`
  becomes its alt text.

Any other Quarto syntax stops the build. Add a rule here rather than publish
syntax that GitHub prints as text.

It uses only the standard library.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
SOURCE = DOCS / "index.qmd"
README = ROOT / "README.md"

SITE_URL = "https://nlebovits.github.io/landsat-lst-pipeline/"
REPO_URL = "https://github.com/nlebovits/landsat-lst-pipeline"

#: Everything README.md carries that the homepage does not: badges, then one
#: line of links into the docs.
HEADER = f"""\
[![CI]({REPO_URL}/actions/workflows/ci.yml/badge.svg)]({REPO_URL}/actions/workflows/ci.yml)
[![Docs]({REPO_URL}/actions/workflows/docs.yml/badge.svg)]({REPO_URL}/actions/workflows/docs.yml)

[Docs]({SITE_URL}) | [Quickstart]({SITE_URL}quickstart.html) | [Tutorial]({SITE_URL}tutorials/pergamino.html)
"""

#: The README drops the `style` attributes that size the homepage figure, and
#: GitHub shows an image at its `width` and `height` attributes instead. The
#: README scales those by this factor, which shows the 600 px city grid at
#: 420 px.
HTML_SCALE = 0.7

NOTICE = (
    "<!-- Generated from docs/index.qmd by .github/scripts/build_readme.py. "
    "Edit those and run the script. -->"
)

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_TITLE = re.compile(r"^title:\s*(.+?)\s*$", re.MULTILINE)
_RAW_HTML = re.compile(r"^```\{=html\}\n(.*?)^```\n", re.DOTALL | re.MULTILINE)
_INCLUDE = re.compile(r"^\{\{< include (\S+) >\}\}$", re.MULTILINE)
_VIDEO = re.compile(r'^\{\{< video (\S+?)(?: title="([^"]*)")? >\}\}$', re.MULTILINE)
_YOUTUBE_ID = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})")
_HEADING_ATTRS = re.compile(r"^(#{1,6} .*?)\s*\{[^}\n]*\}$", re.MULTILINE)
_IMAGE_ATTRS = re.compile(r"(!\[)([^\]]*)(\]\([^)\s]+\))\{([^}\n]*)\}")
_FIG_ALT = re.compile(r'fig-alt="([^"]*)"')
_LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")
_HTML_PATH = re.compile(r'\b(src|srcset)="([^"]+)"')
_HTML_SIZE = re.compile(r'\b(width|height)="(\d+)"')
_PICTURE = re.compile(r"<picture>.*?(<img\b[^>]*>).*?</picture>", re.DOTALL)
_STYLE = re.compile(r'\s+style="[^"]*"')
_LEFTOVER = ("{{<", "{=", ":::")


def title_of(front_matter: str) -> str:
    match = _TITLE.search(front_matter)
    if not match:
        raise ValueError(f"{SOURCE.relative_to(ROOT)} has no title")
    return match.group(1).strip("\"'")


def site_target(target: str, image: bool) -> str:
    """Where a link the site resolves under `docs/` points from README.md."""
    if "://" in target or target.startswith(("#", "mailto:", "./")):
        return target
    path, hash_, fragment = target.lstrip("/").partition("#")
    anchor = f"{hash_}{fragment}"
    if not image and path.endswith(".qmd"):
        page = path.removesuffix(".qmd")
        if page == "index" or page.endswith("/index"):
            return f"{SITE_URL}{page.removesuffix('index')}{anchor}"
        return f"{SITE_URL}{page}.html{anchor}"
    return f"docs/{path}{anchor}"


def _include(match: re.Match[str]) -> str:
    return (DOCS / match.group(1).lstrip("/")).read_text(encoding="utf-8").strip()


def _video(match: re.Match[str]) -> str:
    url, title = match.group(1), match.group(2) or "Video"
    found = _YOUTUBE_ID.search(url)
    if not found:
        raise ValueError(f"only YouTube videos convert for GitHub, not {url}")
    still = f"images/youtube-{found.group(1)}.jpg"
    if not (DOCS / still).is_file():
        raise ValueError(
            f"docs/{still} is missing. Run 'uv run --group docs python "
            f"docs/images/build_video_thumbnail.py {found.group(1)}'."
        )
    # Relative to docs/, like every image path on the page. The link pass
    # makes it a path from the repository root.
    return f"[![{title}]({still})]({url})"


def _raw_html(match: re.Match[str]) -> str:
    """The block's HTML, centered, scaled, and between Vale markers.

    GitHub ignores CSS centering and honors `align="center"` on a `div`.

    Vale skips a fenced block in the homepage source, and the markers keep it
    skipping the same HTML here. Without them it reads attribute text such as
    an `alt` that the source never puts in front of it.
    """
    html = _PICTURE.sub(r"\1", match.group(1))
    # The site's CSS sizes the figure, and GitHub would keep its `width: 100%`
    # over the `width` attribute.
    html = _STYLE.sub("", html)
    html = _HTML_PATH.sub(
        lambda m: f'{m.group(1)}="{site_target(m.group(2), image=True)}"',
        html,
    )
    html = _HTML_SIZE.sub(
        lambda m: f'{m.group(1)}="{round(int(m.group(2)) * HTML_SCALE)}"', html
    )
    return f'<!-- vale off -->\n<div align="center">\n{html}</div>\n<!-- vale on -->\n'


def _image_attrs(match: re.Match[str]) -> str:
    alt = _FIG_ALT.search(match.group(4))
    return f"{match.group(1)}{alt.group(1) if alt else match.group(2)}{match.group(3)}"


def _link(match: re.Match[str]) -> str:
    bang, text, target = match.groups()
    return f"{bang}[{text}]({site_target(target, image=bool(bang))})"


def convert(source: str) -> str:
    """README.md's text for one homepage source."""
    front = _FRONT_MATTER.match(source)
    if not front:
        raise ValueError(f"{SOURCE.relative_to(ROOT)} has no front matter")
    title = title_of(front.group(1))
    body = source[front.end() :]
    body = _RAW_HTML.sub(_raw_html, body)
    body = _INCLUDE.sub(_include, body)
    body = _VIDEO.sub(_video, body)
    body = _HEADING_ATTRS.sub(r"\1", body)
    body = re.sub(rf"^# {re.escape(title)}\n+", "", body, flags=re.MULTILINE)
    body = _IMAGE_ATTRS.sub(_image_attrs, body)
    body = _LINK.sub(_link, body)
    for marker in _LEFTOVER:
        if marker in body:
            line = next(line for line in body.splitlines() if marker in line)
            raise ValueError(f"no GitHub form for this Quarto syntax: {line!r}")
    return f"{NOTICE}\n\n# {title}\n\n{HEADER}\n{body.strip()}\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="fail if README.md is stale"
    )
    args = parser.parse_args(argv)
    built = convert(SOURCE.read_text(encoding="utf-8"))
    current = README.read_text(encoding="utf-8") if README.exists() else ""
    if args.check:
        if current != built:
            print(
                "README.md differs from docs/index.qmd. Run "
                "'python3 .github/scripts/build_readme.py' and commit README.md."
            )
            return 1
        return 0
    if current != built:
        README.write_text(built, encoding="utf-8")
        print("Wrote README.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
