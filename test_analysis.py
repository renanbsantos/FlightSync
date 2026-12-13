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
        from fractions import Fraction
        from resolve_xml import segments
        for fps in (60,Fraction(60000,1001),30,Fraction(30000,1001)):
            for rate in (0.999,1.001,1.0,1.00016):
                cuts = list(segments(125,15800,300.4,rate,fps))
                self.assertEqual(cuts[0][0],125)
                self.assertEqual(sum(size for *_,size in cuts),15800-125)
                for (at,source,size),(after,*_) in zip(cuts,cuts[1:]+[(15800,)]):
                    self.assertEqual(at+size,after)
                    for t in (at,at+size-1):
                        # Resolve plays each clip frame for frame at its nominal rate.
                        shown = float((source+Fraction((t-at)*round(Fraction(fps)),60))/Fraction(fps))
                        self.assertLessEqual(abs(shown-(300.4+t)*rate/60),.5/float(fps)+1e-9)
            # Never before the first frame; stops at the end of the file.
            cuts = list(segments(0,600,-1.4,1.0,fps,int(10*fps)))
            self.assertIn(sum(size for *_,size in cuts),range(595,601))
            self.assertGreaterEqual(min(source for _,source,_ in cuts),0)
            for at,source,size in cuts:
                self.assertLess(source+Fraction((size-1)*round(Fraction(fps)),60),int(10*fps))
            # Footage that Resolve plays at its real speed needs no cuts.
            if fps in (60,30):
                self.assertEqual(len(list(segments(0,20000,7,1.0,fps))),1)

    def test_timecode(self):
        from fractions import Fraction
        from resolve_xml import timecode
        gopro = Fraction(30000,1001)
        self.assertEqual(timecode("08:15:38:06",gopro),((8*60+15)*60+38)*30+6)
        self.assertEqual(timecode("00:01:00;02",gopro),1800)
        self.assertEqual(timecode(None,60),0)
        self.assertEqual(timecode("garbage",60),0)

    def test_plan_follows_real_time_of_conformed_clip(self):
        # GoPro 29.97 fps with timecode against a 60 fps DVR, 45 s apart, no clock drift.
        from fractions import Fraction
        from unittest.mock import patch
        import resolve_xml
        meta = {"hd.mp4": dict(width=2704,height=2028,duration="300",r_frame_rate="30000/1001",
                               frames="8991",timecode="892146"),
                "dvr.mp4": dict(width=1280,height=720,duration="280",r_frame_rate="60",
                                frames="16800",timecode="0")}
        job = {"frames":15000,"tracks":{"HD":dict(files=["hd.mp4"],skip=2711),
                                       "DVR":dict(files=["dvr.mp4"],skip=0,fit=dict(lag=2711,rate=1.0))}}
        with patch("resolve_xml.probe",side_effect=lambda p:(meta[p],None)):
            clips, runs, length = resolve_xml.plan(job)
            self.assertEqual(length,15000)
            hd = clips[0]
            self.assertEqual(hd.source.at(hd.index),str(Fraction(892146+1354,30))+"s")
            for c,r in runs:
                for t in (r.start,r.start+r.length-1):
                    hd_real = hd.shown(t)/hd.source.fps
                    dvr_real = r.shown(t)/r.source.fps
                    self.assertLessEqual(abs(float(hd_real-45.1833-dvr_real)),1/60+1e-3)
            # The GoPro runs 0.1 % fast, so the DVR skips a frame about every 17 s.
            self.assertGreater(len(runs),10)

    def test_gopro_chapters(self):
        from motor import chapter, order
        names = ["GOPR0502.MP4","GP010501.MP4","GOPR0501.MP4","GX020600.MP4","GX010600.MP4","DJI_0003.MP4"]
        ordered = [p.name for p in sorted(map(Path,names),key=order)]
        self.assertEqual(ordered.index("GP010501.MP4"),ordered.index("GOPR0501.MP4")+1)
        self.assertEqual(ordered.index("GX020600.MP4"),ordered.index("GX010600.MP4")+1)
        self.assertEqual(chapter(Path("GP010501.MP4")),("GP",501,1))
        self.assertEqual(chapter(Path("GOPR0501.MP4")),("GP",501,0))
        self.assertIsNone(chapter(Path("hdz_0512.mp4")))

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
