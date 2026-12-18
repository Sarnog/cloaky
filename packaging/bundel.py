"""Wat de PyInstaller-bundels van de app en de webversie gemeen hebben."""

from PyInstaller.utils.hooks import collect_dynamic_libs

# De apparaat-plugins van OpenVINO (CPU, GPU, AUTO) worden pas tijdens het draaien op bestandsnaam
# gezocht en zijn dus onzichtbaar voor de analyse van PyInstaller: zonder deze regel start de app
# wel, maar ziet OpenVINO geen enkel rekenapparaat. De NPU-plugin gaat mee (een Intel-NPU wordt
# gebruikt als hij de snelste is); frontends voor andere formaten hebben we niet nodig (alleen
# het eigen IR-formaat) en blijven buiten de bundel.
ONGEBRUIKT = ("paddle", "tensorflow", "pytorch", "jax", "onnx", "gguf")

# Conversietools en telemetrie van OpenVINO zijn niet nodig en gaan bewust niet mee (AVG)
UITSLUITEN = ["openvino.tools", "openvino_telemetry"]


def openvino_libs() -> list[tuple[str, str]]:
    """De bibliotheken van OpenVINO die de bundel moet bevatten."""
    return [
        lib
        for lib in collect_dynamic_libs("openvino")
        if not any(n in lib[0].lower() for n in ONGEBRUIKT)
    ]
