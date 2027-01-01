"""Test tracciamento PID: il verde (pallino/active) = solo le NOSTRE istanze."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from packetradio.core import process


class TestOurInstanceTracking(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self._patch = mock.patch.object(
            process, "_pid_file", side_effect=lambda tool: self.dir / f"{tool}.pid")
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_track_e_our_running(self):
        pid = os.getpid()          # processo vivo (noi stessi)
        process.track("rnsd", pid)
        self.assertIn(pid, process.our_running("rnsd"))
        self.assertTrue(process.our_is_running("rnsd"))

    def test_pid_morto_scartato(self):
        process.track("rnsd", os.getpid())
        (self.dir / "rnsd.pid").write_text("99999999\n")
        self.assertEqual(process.our_running("rnsd"), [])

    def test_istanza_esterna_non_nostra(self):
        """Processo avviato da altri (nessun PID tracciato) -> not ours."""
        self.assertEqual(process.our_running("rnsd"), [])
        self.assertFalse(process.our_is_running("gpsd"))


if __name__ == "__main__":
    unittest.main()
