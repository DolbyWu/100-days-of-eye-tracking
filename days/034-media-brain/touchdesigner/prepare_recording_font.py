"""Bake Arimo glyphs for the Day 34 TouchDesigner renderer."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


EM = 72
FONT = (Path(__file__).resolve().parents[2] / "033-gaze-into-tiny" / "touchdesigner"
        / "assets" / "Arimo-wght.ttf")
GLYPHS = "".join(map(chr, range(32, 127))) + "–—−→×°±"


def main():
    masks = np.zeros((2, len(GLYPHS), 112, 112), dtype=np.uint8)
    geometry = np.zeros((2, len(GLYPHS), 4), dtype=np.int16)
    advance = np.zeros((2, len(GLYPHS)), dtype=np.float32)
    for face, style in enumerate(("Regular", "Bold")):
        font = ImageFont.truetype(str(FONT), EM)
        font.set_variation_by_name(style)
        for index, glyph in enumerate(GLYPHS):
            left, top, right, bottom = font.getbbox(glyph, anchor="ls")
            width, height = right - left, bottom - top
            geometry[face, index] = left, top, width, height
            advance[face, index] = font.getlength(glyph)
            if width and height:
                image = Image.new("L", (width, height))
                ImageDraw.Draw(image).text((-left, -top), glyph, font=font, anchor="ls", fill=255)
                masks[face, index, :height, :width] = np.asarray(image)
    target = Path(__file__).with_name("assets") / "recording_font.npz"
    np.savez_compressed(target, em=np.array(EM), glyphs=np.array(GLYPHS),
                        masks=masks, geometry=geometry, advance=advance)


if __name__ == "__main__":
    main()
