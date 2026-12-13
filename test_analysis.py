import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import cena
import signal_cache


class AnalysisTests(unittest.TestCase):
    def test_cache_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "clip.mp4"
            source.write_bytes(b"first")
            with patch("signal_cache.directory", return_value=root/"cache"):
                def read():
                    return signal_cache.cached(source,"scene",lambda: next(values))
                values = iter(np.full((2,48),i,dtype=float) for i in range(3))
                self.assertEqual(read()[0,0],0)
                self.assertEqual(read()[0,0],0)
                source.write_bytes(b"changed")
                self.assertEqual(read()[0,0],1)
                signal_cache.key(source,"scene").write_bytes(b"broken")
                self.assertEqual(read()[0,0],2)
                audio = signal_cache.cached(source,"audio",lambda: np.ones(8))
                self.assertEqual(audio.shape,(8,))

    def test_cpu_fallback(self):
        with patch("cena.hwdevices_available",return_value=["cuda"]), patch("cena.HWAccel"), \
                patch("cena._decode",side_effect=[RuntimeError("driver"),"cpu"]) as decode:
            self.assertEqual(cena.signature("clip.mp4",accelerate=True),"cpu")
            decode.assert_called_with("clip.mp4","pt",None)

    def test_no_write_access(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"source"
            p.touch()
            with patch("signal_cache.directory",return_value=p):
                self.assertEqual(signal_cache.cached(p,"audio",lambda: np.ones(2)).size,2)
    def test_normal_speed_dvr_segments(self):
        from resolve_xml import segments
        for rate in (0.999,1.001,1.0):
            cuts = list(segments(125,15800,300,rate))
            frames = [source+i for _,source,size in cuts for i in range(size)]
            self.assertEqual(frames,[round((300+i)*rate) for i in range(125,15800)])

    def test_drift_lag_matches_timeline_model(self):
        # The export maps DVR = (HD - lag) * rate, in 60 fps frames.
        from cena import compare, verify
        rng = np.random.default_rng(3)
        n = 3000
        raw = rng.normal(size=(n+400,48))
        kernel = np.ones(5)/5
        x = np.apply_along_axis(lambda c: np.convolve(c,kernel,"same"),0,raw)
        for lag,rate in ((2000,0.999),(2000,1.001)):
            index = (np.arange(2400)*4/rate+lag)/4
            i = np.floor(index).astype(int)
            f = (index-i)[:,None]
            y = x[i]*(1-f)+x[i+1]*f
            fit = verify(x[:n],y,compare(x[:n],y)[2])
            self.assertLessEqual(abs(fit["lag"]-lag),1)
            self.assertAlmostEqual(fit["rate"],rate,delta=5e-4)

    def test_original_frame_offset(self):
        from refine import correction
        rng = np.random.default_rng(10)
        times = np.arange(-120,120)/60
        features = rng.normal(size=(240,48))
        x = np.column_stack((times,features))
        y = np.column_stack((times,np.roll(features,4,axis=0)))
        self.assertEqual(correction(x,y,1),4)
        self.assertIsNone(correction(x,np.zeros_like(y),1))
