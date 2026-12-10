"""Check the links in the repository's prose and in the rendered docs site.

    python3 .github/scripts/check_links.py [FILE ...]
    python3 .github/scripts/check_links.py --site docs/_site

With no FILE it checks every tracked Markdown and Quarto file. With `--site`
it checks the HTML pages of a rendered site instead. `lychee.toml` at the
repository root holds the shared settings. This script adds the options that
need an absolute path, which a configuration file cannot hold.

Two kinds of link point at things a branch has not published yet: pages of the
docs site, and files on `main` in this repository. The script remaps both to
files in the checkout. A pull request that adds a page and links to it passes,
and a link to a page that exists nowhere fails before anything deploys.

lychee reads a `.qmd` file as plain text, whatever `--default-extension` says.
It checks every absolute URL in the file, code cells included, and skips
relative links. The `--site` run reads the rendered HTML, where it skips code
blocks and checks relative links.

The script runs lychee at `VERSION`. A lychee on PATH at that version runs as
is. Otherwise the script downloads the release for this platform once, checks
its SHA-256, and keeps it under the user cache directory. It needs network
access and uses only the standard library.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "0.24.2"

#: Release asset and its SHA-256 for each (system, machine) pair, from
#: https://github.com/lycheeverse/lychee/releases/tag/lychee-v0.24.2.
ASSETS = {
    ("Linux", "x86_64"): (
        "lychee-x86_64-unknown-linux-gnu.tar.gz",
        "1f4e0ef7f6554a6ed33dd7ac144fb2e1bbed98598e7af973042fc5cd43951c9a",
    ),
    ("Linux", "aarch64"): (
        "lychee-aarch64-unknown-linux-gnu.tar.gz",
        "91a7bd65685da41b90ccb9bc867a3d649a7818042dae04ff405e55a25bddee4c",
    ),
    ("Darwin", "arm64"): (
        "lychee-aarch64-apple-darwin.tar.gz",
        "c9d3740ea2d891854d37116c9fba840f37b6e7c89d330e7db84ac333631c4977",
    ),
    ("Darwin", "x86_64"): (
        "lychee-x86_64-apple-darwin.tar.gz",
        "887503a9cff667d322b8d0892b40bf49976eb9507af8483220a3706cdad55978",
    ),
}
RELEASE_URL = (
    "https://github.com/lycheeverse/lychee/releases/download/lychee-v{version}/{asset}"
)

SITE_URL = "https://nlebovits.github.io/landsat-lst-pipeline/"
REPO_URL = "https://github.com/nlebovits/landsat-lst-pipeline/"

ROOT = Path(__file__).resolve().parents[2]
PROSE = ("*.md", "*.mdx", "*.qmd")


def remaps(root: Path, site: Path | None = None) -> list[str]:
    """The `--remap` rules, in the order lychee tries them.

    Without `site`, a docs page maps to its Quarto source: `x.html` to
    `docs/x.qmd`, and a directory to its `index.qmd`. With `site`, every docs
    URL maps to the rendered file.
    """
    site_url = re.escape(SITE_URL)
    repo_url = re.escape(REPO_URL)
    rules = [f"^{repo_url}(?:blob|tree|edit|raw)/main/(.*) {root.as_uri()}/$1"]
    if site is None:
        docs = (root / "docs").as_uri()
        rules += [
            f"^{site_url}(.*)\\.html {docs}/$1.qmd",
            f"^{site_url}(.*/)?$ {docs}/${{1}}index.qmd",
            f"^{site_url}(.*) {docs}/$1",
        ]
    else:
        rules.append(f"^{site_url}(.*) {site.resolve().as_uri()}/$1")
    return rules


def tracked_prose(root: Path) -> list[str]:
    output = subprocess.run(
        ["git", "ls-files", "--", *PROSE],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return output.splitlines()


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "landsat-lst-pipeline" / f"lychee-{VERSION}"


def on_path() -> str | None:
    found = shutil.which("lychee")
    if not found:
        return None
    version = subprocess.run(
        [found, "--version"], capture_output=True, text=True
    ).stdout.split()
    return found if version[-1:] == [VERSION] else None


def download() -> Path:
    """Fetch the pinned release once, verify it, and return the binary."""
    binary = cache_dir() / "lychee"
    if binary.is_file():
        return binary
    key = (platform.system(), platform.machine())
    if key not in ASSETS:
        sys.exit(
            f"No lychee {VERSION} release is pinned for {key[0]} {key[1]}. "
            f"Install lychee {VERSION} on PATH instead."
        )
    asset, digest = ASSETS[key]
    url = RELEASE_URL.format(version=VERSION, asset=asset)
    print(f"Downloading lychee {VERSION} from {url}", file=sys.stderr)
    with urllib.request.urlopen(url, timeout=60) as response:
        payload = response.read()
    actual = hashlib.sha256(payload).hexdigest()
    if actual != digest:
        sys.exit(f"{asset} has SHA-256 {actual}, expected {digest}.")
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        member = next(
            m for m in archive.getmembers() if m.isfile() and m.name.endswith("/lychee")
        )
        extracted = archive.extractfile(member)
        assert extracted is not None
        binary.parent.mkdir(parents=True, exist_ok=True)
        partial = binary.with_suffix(".partial")
        partial.write_bytes(extracted.read())
    partial.chmod(0o755)
    partial.replace(binary)
    return binary


def command(lychee: str, root: Path, files: list[str], site: Path | None) -> list[str]:
    cmd = [lychee, "--config", str(root / "lychee.toml")]
    for rule in remaps(root, site):
        cmd += ["--remap", rule]
    if site is not None:
        cmd += ["--root-dir", str(site.resolve()), "--extensions", "html"]
        inputs = [str(site)]
    else:
        # The README partials link from the site root, as in `/about/x.qmd`,
        # and the root of the site's sources is `docs/`.
        cmd += ["--root-dir", str(root / "docs")]
        inputs = files
    # `--` ends the multi-value options, so a file name never reads as a rule.
    return [*cmd, "--", *inputs]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", help="files to check")
    parser.add_argument("--site", type=Path, help="a rendered site to check")
    args = parser.parse_args(argv)
    if args.site and args.files:
        parser.error("give files or --site, not both")
    files = args.files or ([] if args.site else tracked_prose(ROOT))
    lychee = on_path() or str(download())
    return subprocess.run(command(lychee, ROOT, files, args.site), cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
