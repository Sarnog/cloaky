"""Privacy (AVG): niets gaat de deur uit, ook niet via de telemetrie van een afhankelijkheid."""

import os

import cloaky


def test_openvino_telemetrie_staat_uit() -> None:
    assert cloaky.__version__
    assert os.environ["OPENVINO_TELEMETRY_OPTOUT"] == "1"
