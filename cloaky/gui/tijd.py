"""Tijd als tekst, voor het beeld, de afspeelbalk en het zijpaneel."""


def tijd(seconden: float) -> str:
    return f"{int(seconden) // 60}:{int(seconden) % 60:02d}"


def lees_tijd(tekst: str) -> float | None:
    """Leest "uu:mm:ss", "mm:ss" of "seconden"; None als het geen tijd is."""
    try:
        seconden = 0.0
        for deel in tekst.strip().replace(",", ".").split(":"):
            seconden = seconden * 60 + float(deel)
    except ValueError:
        return None
    return seconden
