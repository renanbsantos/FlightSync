import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class CliTests(unittest.TestCase):
    def run_cli(self, folder, result):
        root = Path(folder)
        for name in ("HD/a.MP4", "HD/a.LRF", "DVR/b.mp4", "out/x"):
            (root/name).parent.mkdir(parents=True, exist_ok=True)
            (root/name).touch()
        status = root/"status.txt"
        with patch("app.run", side_effect=result) as run:
            code = app.cli(["--run", "--hd", str(root/"HD"), "--dvr", str(root/"DVR"),
                            "--out", str(root/"out"), "--status", str(status), "--mode", "PiP"])
        return code, status.read_text(encoding="utf-8").splitlines(), run, root

    def test_reports_files_session_first(self):
        with tempfile.TemporaryDirectory() as folder:
            def result(hd, dvr, out, progress, *options):
                progress("1/2  •  a.MP4")
                target = Path(out)/"FlightSync_x"
                (target/"Voo_001").mkdir(parents=True)
                (target/"Voo_001"/"Voo_001_PiP_1x1_DVR.fcpxml").touch()
                (target/"FPV_PiP_1x1_DVR.fcpxml").touch()
                return target, 1, 0
            code, lines, run, root = self.run_cli(folder, result)
            self.assertEqual(code, 0)
            hd, dvr = run.call_args.args[:2]
            self.assertEqual([p.name for p in hd], ["a.MP4"])
            self.assertEqual([p.name for p in dvr], ["b.mp4"])
            self.assertEqual(lines[0], "PROGRESS 1/2  •  a.MP4")
            self.assertTrue(lines[1].endswith("FPV_PiP_1x1_DVR.fcpxml"))
            self.assertTrue(lines[2].endswith("Voo_001_PiP_1x1_DVR.fcpxml"))
            self.assertTrue(lines[3].startswith("DONE 1 0 "))

    def test_resolve_result_lists_session_first(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/"FlightSync_x"
            (out/"Voo_001").mkdir(parents=True)
            (out/"Voo_001"/"Voo_001_PiP_1x1_DVR.fcpxml").touch()
            (out/"FPV_PiP_1x1_DVR.fcpxml").touch()
            (out/"Resumo.txt").touch()
            app.write_result(Path(folder)/"result.txt", out, 1, 2)
            lines = (Path(folder)/"result.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual([l.split("\\")[-1] for l in lines[:2]],
                             ["FPV_PiP_1x1_DVR.fcpxml", "Voo_001_PiP_1x1_DVR.fcpxml"])
            self.assertEqual(lines[2], f"DONE 1 2 {out}")

    def test_accepts_ascii_layout_alias(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"v").mkdir()
            with patch("app.run", side_effect=ValueError("x")) as run:
                app.cli(["--run", "--hd", str(root/"v"), "--dvr", str(root/"v"), "--out", folder,
                         "--status", str(root/"s.txt"), "--mode", "Sync"])
            self.assertEqual(run.call_args.args[4], "Só sincronizar")

    def test_reports_analysis_error(self):
        with tempfile.TemporaryDirectory() as folder:
            code, lines, _, _ = self.run_cli(folder, ValueError("Nenhum par\nconfirmado"))
            self.assertEqual(code, 1)
            self.assertEqual(lines, ["ERROR Nenhum par confirmado"])
