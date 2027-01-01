"""Test di core/availability.actions(): stato di TUTTI i pulsanti (start, stop, controlli)."""
import unittest
from unittest import mock

from packetradio.core import availability, config as C, sdr, status

CFG = C.deep_merge(C.DEFAULTS, {})


def _st(*, dw=False, pat=False, rnsd=False, yaac=False, gpsd=False, ax25=False, tnc=False,
        sdr_app=None):
    return {
        "identity": "IU3IOK",
        "direwolf": {"running": dw, "pids": [1] if dw else []},
        "pat": {"running": pat, "pids": [1] if pat else []},
        "ax25": {"iface": "ax0", "present": ax25, "addr": "ax0 44.0.0.1/28" if ax25 else ""},
        "rnsd": {"running": rnsd, "pids": [1] if rnsd else []},
        "yaac": {"running": yaac, "pids": [1] if yaac else []},
        "gpsd": {"running": gpsd},
        "rtl433": {"running": sdr_app == "rtl_433"},
        "dump1090": {"running": sdr_app == "dump1090"},
        "tncattach": {"iface": "tnc0", "present": tnc, "addr": ""},
    }


def acts(cfg=None, hw=None, fldigi=False, **kw):
    """azioni con hardware/stato simulati (nessun processo reale)."""
    h = {"audio": True, "rnode": True, "gps": True, "sdr": True}
    h.update(hw or {})
    with mock.patch.object(availability, "hw", return_value=h), \
            mock.patch.object(status, "collect", return_value=_st(**kw)), \
            mock.patch.object(availability, "_running_x",
                              side_effect=lambda n: bool(fldigi and n == "fldigi")), \
            mock.patch.object(sdr, "sdr_user", return_value=kw.get("sdr_app")):
        return availability.actions(cfg or CFG)


class TestAvailabilityStart(unittest.TestCase):
    def test_mapping_completo(self):
        """Ogni pulsante in BUTTON_ACTIONS ha una chiave presente in actions()."""
        a = acts()
        for bid, key in availability.BUTTON_ACTIONS.items():
            self.assertIn(key, a, f"{bid} -> {key} mancante in actions()")

    def test_mai_nessun_crash_con_hw_assente(self):
        a = acts(hw={"audio": False, "rnode": False, "gps": False, "sdr": False})
        for k, v in a.items():
            self.assertIn(v["state"], ("absent", "ready", "active"), k)


class TestAvailabilityStop(unittest.TestCase):
    """STOP/DOWN: cliccabili SOLO se il servizio e' attivo."""

    def test_tutto_fermo(self):
        a = acts()
        for k in ("dw_stop", "pat_stop", "rnsd_stop", "yaac_stop", "ax25_down",
                  "tncattach_down", "rtl433_stop", "dump1090_stop", "gpsd_stop"):
            self.assertEqual(a[k]["state"], "absent", k)
            self.assertFalse(a[k]["available"], k)

    def test_direwolf_attivo(self):
        a = acts(dw=True)
        self.assertEqual(a["dw_stop"]["state"], "ready")
        self.assertEqual(a["dw_aprs"]["state"], "active")
        self.assertEqual(a["pat"]["state"], "ready")          # dw ok, pat fermo
        self.assertEqual(a["pat_stop"]["state"], "absent")    # pat fermo -> STOP spento

    def test_pat_attivo(self):
        a = acts(dw=True, pat=True)
        self.assertEqual(a["pat_stop"]["state"], "ready")
        self.assertEqual(a["pat"]["state"], "active")

    def test_rnsd_e_yaac(self):
        a = acts(dw=True, rnsd=True, yaac=True)
        self.assertEqual(a["rnsd_stop"]["state"], "ready")
        self.assertEqual(a["yaac_stop"]["state"], "ready")
        self.assertEqual(a["rnsd_apps"]["state"], "ready")
        b = acts()
        self.assertEqual(b["rnsd_apps"]["state"], "absent")   # app Reticulum senza rnsd

    def test_ax25_e_tncattach(self):
        a = acts(dw=True, ax25=True, tnc=True)
        self.assertEqual(a["ax25"]["state"], "active")
        self.assertEqual(a["ax25_down"]["state"], "ready")
        self.assertEqual(a["tncattach"]["state"], "active")
        self.assertEqual(a["tncattach_down"]["state"], "ready")

    def test_sdr(self):
        a = acts(sdr_app="rtl_433")
        self.assertEqual(a["rtl433_stop"]["state"], "ready")
        self.assertEqual(a["rtl433"]["state"], "active")
        self.assertEqual(a["dump1090_stop"]["state"], "absent")
        self.assertEqual(a["dump1090"]["state"], "absent")
        b = acts(sdr_app=None)
        self.assertEqual(b["rtl433_stop"]["state"], "absent")
        self.assertEqual(b["rtl433"]["state"], "ready")

    def test_gpsd(self):
        a = acts(gpsd=True)
        self.assertEqual(a["gpsd_stop"]["state"], "ready")
        self.assertEqual(a["gpsd"]["state"], "active")
        b = acts(hw={"gps": False})
        self.assertEqual(b["gpsd"]["state"], "absent")
        self.assertEqual(b["gpsd_stop"]["state"], "absent")


class TestAvailabilityControlli(unittest.TestCase):
    def test_fldigi_controlli(self):
        self.assertEqual(acts()["fldigi_ctl"]["state"], "absent")
        self.assertEqual(acts(fldigi=True)["fldigi_ctl"]["state"], "ready")
        self.assertEqual(acts(fldigi=True)["fldigi"]["state"], "active")

    def test_ptt_e_tone(self):
        self.assertEqual(acts()["ptt_test"]["state"], "ready")
        self.assertEqual(acts()["tone_test"]["state"], "ready")
        # PTT TEST non usa la scheda audio -> resta cliccabile anche con Direwolf attivo
        self.assertEqual(acts(dw=True)["ptt_test"]["state"], "ready")
        # TONE invece suona sulla scheda audio: bloccato mentre Direwolf la occupa
        self.assertEqual(acts(dw=True)["tone_test"]["state"], "absent")
        self.assertEqual(acts(hw={"audio": False})["ptt_test"]["state"], "absent")
        # PTT OFF e' sempre disponibile (sblocco d'emergenza)
        self.assertEqual(acts()["ptt_off"]["state"], "ready")
        self.assertEqual(acts(hw={"audio": False})["ptt_off"]["state"], "ready")

    def test_rnode(self):
        self.assertEqual(acts()["rnode_info"]["state"], "ready")
        self.assertEqual(acts()["rnode_wifi_off"]["state"], "ready")
        a = acts(hw={"rnode": False})
        for k in ("rnode_info", "rnode_wifi_off", "rnode_normal", "rnode_tnc"):
            self.assertEqual(a[k]["state"], "absent", k)

    def test_winlink(self):
        self.assertEqual(acts()["winlink_ics213"]["state"], "absent")
        self.assertEqual(acts()["pat_connect"]["state"], "absent")
        a = acts(dw=True)
        self.assertEqual(a["winlink_ics213"]["state"], "ready")
        self.assertEqual(a["pat_connect"]["state"], "ready")


if __name__ == "__main__":
    unittest.main()
