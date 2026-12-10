"""Build the README's still for a YouTube video, with a play button drawn on.

GitHub strips the `iframe` a YouTube embed needs, so the README links a still
image to the video instead. A bare frame reads as a picture, and the play
button marks it as a video. `.github/scripts/build_readme.py` uses
`docs/images/youtube-<id>.jpg` for each `{{< video >}}` on the homepage, and
stops when the file is missing.

    uv run --group docs python docs/images/build_video_thumbnail.py <video-id>
"""

from __future__ import annotations

import io
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
WIDTH = 960
BUTTON_RED = (255, 0, 0)


def frame(video_id: str) -> Image.Image:
    """The largest still YouTube serves for the video."""
    for name in ("maxresdefault", "hqdefault"):
        url = f"https://img.youtube.com/vi/{video_id}/{name}.jpg"
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return Image.open(io.BytesIO(response.read())).convert("RGB")
        except urllib.error.HTTPError:
            continue
    raise SystemExit(f"YouTube serves no still for {video_id}")


def with_play_button(image: Image.Image) -> Image.Image:
    """Scale to WIDTH and draw YouTube's red play button in the center."""
    image = image.resize((WIDTH, round(image.height * WIDTH / image.width)))
    draw = ImageDraw.Draw(image)
    w, h = WIDTH // 7, WIDTH // 10
    cx, cy = image.width // 2, image.height // 2
    draw.rounded_rectangle(
        (cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2),
        radius=h // 4,
        fill=BUTTON_RED,
    )
    side = h * 0.42
    draw.polygon(
        [
            (cx - side * 0.4, cy - side / 2),
            (cx - side * 0.4, cy + side / 2),
            (cx + side * 0.6, cy),
        ],
        fill="white",
    )
    return image


def main(argv: list[str]) -> None:
    if len(argv) != 1:
        raise SystemExit(__doc__)
    video_id = argv[0]
    out = HERE / f"youtube-{video_id}.jpg"
    with_play_button(frame(video_id)).save(out, quality=82, optimize=True)
    print(f"{out.name}: {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main(sys.argv[1:])
