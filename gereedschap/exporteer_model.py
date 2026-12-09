"""Maakt cloaky/modellen/yolo26n-pose.{xml,bin} opnieuw uit de Ultralytics-gewichten.

Alleen voor ontwikkelaars; de app zelf heeft Ultralytics en PyTorch niet nodig.
    pip install ultralytics openvino
    python gereedschap/exporteer_model.py
"""

import shutil
from pathlib import Path

from ultralytics import YOLO

DOEL = Path(__file__).parent.parent / "cloaky" / "modellen"

# end2end: de uitvoer is al ontdubbeld (geen NMS in de app); FP16 houdt het model klein en snel
uitvoer = Path(
    YOLO("yolo26n-pose.pt").export(format="openvino", half=True, imgsz=640, end2end=True)
)
for bestand in ("yolo26n-pose.xml", "yolo26n-pose.bin"):
    shutil.copy(uitvoer / bestand, DOEL / bestand)
