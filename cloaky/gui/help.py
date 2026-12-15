"""Help-venster: alle sneltoetsen en de bediening met de muis, per onderwerp."""

from html import escape

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout, QWidget

from cloaky import teksten


def help_html() -> str:
    """De onderwerpen uit teksten.py als kop met een tabel van toets en uitleg."""
    delen = []
    for kop, regels in teksten.HELP_ONDERWERPEN:
        rijen = "".join(
            f"<tr><td><b>{escape(toets)}</b>&nbsp;&nbsp;</td><td>{escape(uitleg)}</td></tr>"
            for toets, uitleg in regels
        )
        delen.append(f"<h3>{escape(kop)}</h3><table cellpadding='2'>{rijen}</table>")
    return "".join(delen)


def help_venster(ouder: QWidget) -> QDialog:
    venster = QDialog(ouder)
    venster.setWindowTitle(teksten.HELP_TITEL)
    venster.resize(640, 640)
    tekst = QTextBrowser()
    tekst.setHtml(help_html())
    knoppen = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    knoppen.rejected.connect(venster.reject)
    indeling = QVBoxLayout(venster)
    indeling.addWidget(tekst)
    indeling.addWidget(knoppen)
    return venster
