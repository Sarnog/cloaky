"""Gedeelde testinstellingen."""

import os

# GUI-tests zonder zichtbaar venster: werkt lokaal én in CI zonder scherm
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
