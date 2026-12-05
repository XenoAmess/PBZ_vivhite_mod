"""Prepare the deep-space plates for the BaiQi dance film."""

from dataclasses import dataclass
from pathlib import Path
import random

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageOps


SIZE = (3840, 2160)
SKY_SIZE = (4032, 2268)
FPS = 30


@dataclass(frozen=True)
class Scene:
    key: str
    start: int


SCENES = (Scene("quiet", 0), Scene("nebula", 514), Scene("orbit", 1924), Scene("light", 4211), Scene("quiet", 6211))
PLATES = {"quiet": (.86, .78), "nebula": (.79, .87), "orbit": (.68, .80), "light": (.80, .83)}


def sky_plate(source: Path, destination: Path, brightness: float, saturation: float):
    with Image.open(source) as opened:
        base = ImageOps.fit(opened.convert("RGB"), SKY_SIZE, Image.Resampling.LANCZOS)
    base = ImageEnhance.Color(base).enhance(saturation)
    height, width = base.height, base.width
    y, x = np.ogrid[-1.:1.:complex(height), -1.:1.:complex(width)]
    edge = 1. - .17 * np.minimum(1., (x * x + y * y) * .55)
    base = Image.fromarray(np.rint(np.asarray(base, dtype=np.float32) * (brightness * edge[..., None])).astype(np.uint8))

    rng = random.Random(217)
    stars = Image.new("RGBA", SKY_SIZE)
    draw = ImageDraw.Draw(stars)
    for _ in range(490 if brightness > .82 else 620):
        x, y = rng.randrange(width), rng.randrange(height)
        color = rng.choice(((171, 199, 243), (226, 215, 248), (224, 210, 170)))
        alpha = rng.randrange(14, 60 if y < 1770 else 42)
        radius = rng.choices((.65, 1., 1.5, 2.5), (45, 35, 18, 2))[0]
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(*color, alpha))
    Image.alpha_composite(base.convert("RGBA"), stars).convert("RGB").save(destination, compress_level=3)


def build_assets(work):
    scene = work / "graphics"
    scene.mkdir(exist_ok=True)
    for key, (brightness, saturation) in PLATES.items():
        sky_plate(work / f"{key}_ground_plate.png", scene / f"solitary_{key}.png", brightness, saturation)
    return scene
