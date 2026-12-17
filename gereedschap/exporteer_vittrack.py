"""Maakt cloaky/modellen/vittrack.{xml,bin} uit het VitTrack-ONNX-model van OpenCV Zoo (Apache-2.0).

Alleen voor ontwikkelaars; de app leest alleen het OpenVINO-formaat.
    pip install openvino
    python gereedschap/exporteer_vittrack.py pad/naar/object_tracking_vittrack_2023sep.onnx
"""

import sys
from pathlib import Path

import openvino as ov

DOEL = Path(__file__).parent.parent / "cloaky" / "modellen" / "vittrack.xml"

# FP16 houdt het model klein; de CPU rekent in de app toch in f32
ov.save_model(ov.convert_model(sys.argv[1]), DOEL, compress_to_fp16=True)
