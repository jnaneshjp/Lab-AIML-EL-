"""Training-only augmentation for slot crops (albumentations).

Why only on the training split: augmentation simulates variation we expect at test time (lighting,
blur, noise, small shifts). Applying it to val/test would change the very images we measure on.

What we deliberately do NOT do: large rotations or perspective warps — a tilted stone *is* an
ellipse, so a strong warp would turn an ``ok`` crop into something that looks ``tilted`` while keeping
the ``ok`` label (label noise). Horizontal/vertical flips and 90° rotations keep a round stone round.
"""

from __future__ import annotations

import numpy as np


def train_augmenter(seed: int = 0):
    """The augmentation pipeline used by the stage-2 CNN (train split only)."""
    import albumentations as A

    return A.Compose([
        A.HorizontalFlip(p=0.5),
        A.VerticalFlip(p=0.5),
        A.RandomRotate90(p=0.5),
        A.RandomBrightnessContrast(brightness_limit=0.2, contrast_limit=0.2, p=0.7),
        A.HueSaturationValue(hue_shift_limit=4, sat_shift_limit=10, val_shift_limit=8, p=0.3),
        A.OneOf([A.GaussianBlur(blur_limit=(3, 3)), A.MotionBlur(blur_limit=3)], p=0.25),
        A.GaussNoise(std_range=(0.01, 0.04), p=0.25),
        A.Affine(translate_percent=(-0.04, 0.04), scale=(0.95, 1.05), p=0.4),
    ], seed=seed)


def augment_batch(crops: list[np.ndarray], split: str, seed: int = 0) -> list[np.ndarray]:
    """Augment crops of the *training* split; any other split is returned unchanged (and a test asserts it)."""
    if split != "train":
        return crops
    aug = train_augmenter(seed)
    return [aug(image=c)["image"] for c in crops]
