"""Test di core/winlink.py: form ICS-213 + compose/connect con un finto ``pat``."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from packetradio.core import config as C
from packetradio.core import winlink

FAKE_PAT = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["PAT_ARGS_OUT"], "w") as f:
    f.write(json.dumps(sys.argv[1:]))
if os.environ.get("PAT_READ_STDIN") == "1":
    with open(os.environ["PAT_STDIN_OUT"], "w") as f:
        f.write(sys.stdin.read())
print("PAT-OK " + " ".join(sys.argv[1:]))
sys.exit(int(os.environ.get("PAT_RC", "0")))
"""

CFG = C.deep_merge(C.DEFAULTS, {
    "identity": {"callsign": "IU3IOK", "ssid": 0, "locator": "JN65CO"},
    "winlink": {"gateway": "IU3XYZ", "alias": "telnet"},
})


class TestWinlinkForm(unittest.TestCase):
    def test_ics213_text_fields(self):
        txt = winlink.ics213_text(CFG, to="IU3XYZ", subject="Prova",
                                  message="Linea1\nLinea2", date="2027-01-01 10:00 UTC")
        for needle in ("ICS 213 - GENERAL MESSAGE", "1. TO:           IU3XYZ",
                       "3. SUBJECT:      Prova", "2027-01-01 10:00 UTC",
                       "   Linea1", "   Linea2", "7. SENDER:       IU3IOK",
                       "LOCATOR: JN65CO"):
            self.assertIn(needle, txt)

    def test_build_ics213_salva_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(winlink, "outbox_dir", lambda: Path(tmp)):
                r = winlink.build_ics213(CFG, to="IU3XYZ", message="test")
                self.assertTrue(r["ok"], r["detail"])
                p = Path(r["path"])
                self.assertTrue(p.is_file())
                self.assertTrue(p.name.startswith("ICS213-") and p.name.endswith(".txt"))
                self.assertIn("IU3XYZ", p.read_text(encoding="utf-8"))
                r2 = winlink.build_ics213(CFG, to="IU3XYZ", message="test2")
                self.assertNotEqual(r["path"], r2["path"])   # nessun overwrite

    def test_build_ics213_validazione(self):
        self.assertFalse(winlink.build_ics213(CFG, to="", message="x")["ok"])
        self.assertFalse(winlink.build_ics213(CFG, to="IU3XYZ", message="  ")["ok"])

    def test_connect_target(self):
        self.assertEqual(winlink.connect_target(CFG), "ax25:///IU3XYZ")
        self.assertEqual(winlink.connect_target(CFG, gateway="RM1ABC"), "ax25:///RM1ABC")
        self.assertEqual(winlink.connect_target(CFG, gateway="ax25:///X"), "ax25:///X")
        self.assertEqual(winlink.connect_target({"winlink": {"alias": "p2p"}}), "p2p")
        self.assertEqual(winlink.connect_target(CFG, url="telnet"), "telnet")
        self.assertEqual(winlink.connect_target({}, alias="telnet"), "telnet")
        self.assertEqual(winlink.connect_target({}), "telnet")


class TestWinlinkPat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.fake = d / "pat"
        self.fake.write_text(FAKE_PAT, encoding="utf-8")
        self.fake.chmod(self.fake.stat().st_mode | stat.S_IEXEC)
        self.args_out = d / "args.json"
        self.stdin_out = d / "stdin.txt"
        self.env = mock.patch.dict(os.environ, {
            "PAT_ARGS_OUT": str(self.args_out), "PAT_STDIN_OUT": str(self.stdin_out),
            "PAT_RC": "0", "PAT_READ_STDIN": "0"})
        self.env.start()
        self.pat = mock.patch.object(winlink, "pat_exe", return_value=str(self.fake))
        self.pat.start()
        self.outbox = mock.patch.object(winlink, "outbox_dir", lambda: d / "outbox")
        self.outbox.start()

    def tearDown(self):
        self.outbox.stop()
        self.pat.stop()
        self.env.stop()
        self.tmp.cleanup()

    def _args(self):
        return json.loads(self.args_out.read_text())

    def test_compose_posta_in_outbox(self):
        os.environ["PAT_READ_STDIN"] = "1"
        r = winlink.compose(CFG, "IU3XYZ", "ICS-213 prova", "corpo del messaggio")
        self.assertTrue(r["ok"], r["detail"])
        self.assertEqual(self._args(), ["compose", "-s", "ICS-213 prova", "IU3XYZ"])
        self.assertEqual(self.stdin_out.read_text(), "corpo del messaggio")

    def test_compose_destinatari_multipli_e_allegato(self):
        os.environ["PAT_READ_STDIN"] = "1"
        att = Path(self.tmp.name) / "form.txt"
        att.write_text("form", encoding="utf-8")
        r = winlink.compose(CFG, "A1AW, B2BX", "sub", "body", attachments=[str(att)],
                            from_addr="IU3IOK-10")
        self.assertTrue(r["ok"], r["detail"])
        self.assertEqual(self._args(), ["compose", "-s", "sub", "-r", "IU3IOK-10",
                                       "-a", str(att), "A1AW", "B2BX"])

    def test_compose_fallito(self):
        os.environ["PAT_RC"] = "1"
        r = winlink.compose(CFG, "IU3XYZ", "sub", "body")
        self.assertFalse(r["ok"])
        self.assertIn("PAT-OK", r["detail"])   # output di pat riportato

    def test_connect(self):
        r = winlink.connect(CFG, timeout=5)
        self.assertTrue(r["ok"], r["detail"])
        self.assertEqual(self._args(), ["connect", "ax25:///IU3XYZ"])
        self.assertIn("ax25:///IU3XYZ", r["detail"])

    def test_send_ics213_completo(self):
        r = winlink.send_ics213(CFG, "IU3XYZ", subject="ICS-213 test",
                                message="Emergenza: tutto ok", post=True, connect_now=True,
                                timeout=5)
        self.assertTrue(r["ok"], r["detail"])
        self.assertIn("ICS213-", r["path"])
        self.assertIn("outbox", r["detail"])
        self.assertIn("connesso a ax25:///IU3XYZ", r["detail"])
        self.assertTrue(Path(r["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
