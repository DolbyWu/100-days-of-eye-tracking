"""Bake transparent glyph masks from the bundled Arimo Bold typeface."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


EM = 112
LABELS = ("Tiny", "EEG", "MEG", "fMRI", "fNIRS", "iEEG")
FORMULAS = (
    "W = [(x, y, v)]  [50 × 3]    →    H = Tiny(Adapter(W))  [4 × 192]",
    "RMS(g) = √(Σ H[j]² / |S(g)|),   j in S(g)",
)


def main():
    font_path = Path(__file__).with_name("assets") / "Arimo-wght.ttf"
    font = ImageFont.truetype(str(font_path), EM)
    font.set_variation_by_name("Bold")
    words = (*LABELS, *(f"{index}  {label}" for index, label in enumerate(LABELS)),
             "O   360 VIEW", "O   SLOW VIEW", "NEON EYES", "FIRST PERSON",
             "NEON GAZE DATA", "MRI", "5  MRI", *FORMULAS)
    masks = {}
    for word in words:
        left, top, right, bottom = font.getbbox(word)
        mask = Image.new("L", (right - left, bottom - top))
        ImageDraw.Draw(mask).text((-left, -top), word, font=font, fill=255)
        masks[word] = np.asarray(mask.crop(mask.getbbox()))
    path = Path(__file__).with_name("assets") / "gesture_glyphs.npz"
    np.savez_compressed(path, em=np.array(EM), **masks)


if __name__ == "__main__":
    main()
