"""Gedeelde testinstellingen en een synthetische testvideo."""

import os
from pathlib import Path

import av
import numpy as np
import pytest

# GUI-tests zonder zichtbaar venster: werkt lokaal én in CI zonder scherm
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FPS = 10
AANTAL = 20


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """Korte video van 20 frames met een lichte vlek die naar rechts schuift (geen persoon)."""
    pad = tmp_path / "test.mp4"
    with av.open(str(pad), "w") as uit:
        stroom = uit.add_stream("mpeg4", rate=FPS)
        stroom.width, stroom.height, stroom.pix_fmt = 320, 240, "yuv420p"
        for n in range(AANTAL):
            beeld = np.zeros((240, 320, 3), np.uint8)
            beeld[100:140, 10 + n * 10 : 50 + n * 10] = 255
            uit.mux(stroom.encode(av.VideoFrame.from_ndarray(beeld, format="bgr24")))
        uit.mux(stroom.encode())
    return pad
