"""Export: het origineel wordt nooit overschreven."""

from pathlib import Path

import av
import numpy as np
import pytest

from cloaky import teksten
from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Blurkeuze
from cloaky.kern.export import exporteer


def test_export_naar_bronbestand_wordt_geweigerd(video: Path) -> None:
    grootte = video.stat().st_size
    with pytest.raises(ValueError, match=teksten.FOUT_EXPORT_ZELFDE):
        exporteer(video, video, Analyse({}, "CPU"), Blurkeuze(), lambda *_: True)
    assert video.stat().st_size == grootte


def test_geluid_gaat_mee_in_de_export(video: Path, tmp_path: Path) -> None:
    # Voeg een geluidsspoor toe aan de testvideo (1 s stilte), en exporteer
    metgeluid = tmp_path / "geluid.mp4"
    with av.open(str(video)) as bron, av.open(str(metgeluid), "w") as uit:
        beeld = uit.add_stream_from_template(bron.streams.video[0])
        geluid = uit.add_stream("aac", rate=16000)
        for pakket in bron.demux(bron.streams.video[0]):
            if pakket.dts is not None:
                pakket.stream = beeld
                uit.mux(pakket)
        frame = av.AudioFrame.from_ndarray(np.zeros((1, 1024), np.float32), "fltp", "mono")
        frame.sample_rate = 16000
        for n in range(16):
            frame.pts = n * 1024
            uit.mux(geluid.encode(frame))
        uit.mux(geluid.encode())
    doel = tmp_path / "uit.mp4"
    assert exporteer(metgeluid, doel, Analyse({}, "-"), Blurkeuze(), lambda *_: True)
    with av.open(str(doel)) as resultaat:
        assert len(resultaat.streams.audio) == 1
