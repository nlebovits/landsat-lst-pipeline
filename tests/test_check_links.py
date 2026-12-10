"""`.github/scripts/check_links.py` builds the lychee command and its remaps.

Offline: these tests apply the remap rules with Python's `re`, which reads
these patterns the way lychee's Rust `regex` does, and never start lychee.
The pre-push hook and the docs workflow run the network half.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "check_links.py"

_spec = importlib.util.spec_from_file_location("check_links", SCRIPT)
assert _spec and _spec.loader
check = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = check
_spec.loader.exec_module(check)

SITE = check.SITE_URL
REPO = check.REPO_URL


def remap(url: str, rules: list[str]) -> str:
    """Apply the first rule that matches, as lychee does."""
    for rule in rules:
        pattern, target = rule.split(" ", 1)
        if re.search(pattern, url):
            replacement = re.sub(r"\$\{(\d+)\}|\$(\d+)", r"\\g<\1\2>", target)
            return re.sub(pattern, replacement, url)
    return url


@pytest.mark.parametrize(
    ("url", "local"),
    [
        (f"{SITE}quickstart.html", "docs/quickstart.qmd"),
        (f"{SITE}about/methods.html", "docs/about/methods.qmd"),
        (f"{SITE}examples/", "docs/examples/index.qmd"),
        (SITE, "docs/index.qmd"),
        (f"{SITE}images/overview.png", "docs/images/overview.png"),
        (f"{REPO}blob/main/AGENTS.md", "AGENTS.md"),
        (f"{REPO}tree/main/docs/tutorials", "docs/tutorials"),
    ],
)
def test_a_link_to_an_unpublished_page_maps_to_its_source(url, local):
    assert remap(url, check.remaps(ROOT)) == f"{ROOT.as_uri()}/{local}"


def test_the_site_run_maps_every_page_to_the_rendered_file(tmp_path):
    rules = check.remaps(ROOT, site=tmp_path)
    assert remap(f"{SITE}about/methods.html", rules) == (
        f"{tmp_path.as_uri()}/about/methods.html"
    )
    assert remap(f"{REPO}blob/main/README.md", rules) == f"{ROOT.as_uri()}/README.md"


def test_a_link_to_another_repository_or_branch_stays_remote():
    rules = check.remaps(ROOT)
    for url in (
        f"{REPO}blob/docs-site/README.md",
        f"{REPO}issues/38",
        "https://github.com/nlebovits/other/blob/main/README.md",
    ):
        assert remap(url, rules) == url


def test_every_docs_link_in_the_readme_maps_to_a_file_that_exists():
    """The README links only to the site, which a branch has not deployed."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    urls = re.findall(rf"\(({re.escape(SITE)}[^)\s]*)\)", text)
    assert urls
    rules = check.remaps(ROOT)
    for url in urls:
        target = remap(url, rules).removeprefix("file://")
        assert Path(target).exists(), f"{url} maps to {target}"


def test_a_source_run_resolves_site_root_links_against_docs():
    cmd = check.command("lychee", ROOT, ["README.md"], None)
    assert cmd[cmd.index("--root-dir") + 1] == str(ROOT / "docs")
    assert cmd[-2:] == ["--", "README.md"]


def test_a_site_run_reads_only_html(tmp_path):
    cmd = check.command("lychee", ROOT, [], tmp_path)
    assert cmd[cmd.index("--extensions") + 1] == "html"
    assert cmd[cmd.index("--root-dir") + 1] == str(tmp_path.resolve())
    assert cmd[-2:] == ["--", str(tmp_path)]


def test_every_pinned_release_carries_a_sha256():
    for asset, digest in check.ASSETS.values():
        assert asset.startswith("lychee-") and asset.endswith(".tar.gz")
        assert re.fullmatch(r"[0-9a-f]{64}", digest)


def test_the_configuration_patterns_compile():
    config = tomllib.loads((ROOT / "lychee.toml").read_text(encoding="utf-8"))
    for pattern in config["exclude"] + config["exclude_path"]:
        re.compile(pattern)
    assert any(re.search(p, "tests/fixtures/x.md") for p in config["exclude_path"])
