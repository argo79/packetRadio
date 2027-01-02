"""Test di core/availability.actions(): stato di TUTTI i pulsanti (start, stop, controlli)."""
import unittest
from unittest import mock

from packetradio.core import availability, config as C, hardware, sdr, status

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

    def test_gps_controlli_neutri(self):
        """GPS STATUS / CGPS sono controlli: mai verdi (mentre GPSD START e' verde se attivo)."""
        a = acts(gpsd=True)
        self.assertEqual(a["gps_status"]["state"], "ready")
        self.assertEqual(a["gps_cgps"]["state"], "ready")
        self.assertNotEqual(a["gpsd"]["state"], "ready")     # GPSD START = active
        b = acts(gpsd=False)
        self.assertEqual(b["gps_status"]["state"], "ready")
        self.assertEqual(b["gps_cgps"]["state"], "absent")   # cgps richiede gpsd

    def test_pat_web(self):
        self.assertEqual(acts(dw=True, pat=True)["pat_web"]["state"], "ready")
        self.assertEqual(acts(dw=True, pat=False)["pat_web"]["state"], "absent")


class TestAvailabilityControlli(unittest.TestCase):
    def test_fldigi_controlli(self):
        self.assertEqual(acts()["fldigi_ctl"]["state"], "absent")
        self.assertEqual(acts(fldigi=True)["fldigi_ctl"]["state"], "ready")
        self.assertEqual(acts(fldigi=True)["fldigi"]["state"], "active")

    def test_ptt_e_tone(self):
        self.assertEqual(acts()["ptt_test"]["state"], "ready")
        self.assertEqual(acts()["tone_test"]["state"], "ready")
        # PTT TEST e TONE servono solo scheda/PTT presenti: restano cliccabili con Direwolf attivo
        self.assertEqual(acts(dw=True)["ptt_test"]["state"], "ready")
        self.assertEqual(acts(dw=True)["tone_test"]["state"], "ready")
        self.assertEqual(acts(hw={"audio": False})["ptt_test"]["state"], "absent")
        self.assertEqual(acts(hw={"audio": False})["tone_test"]["state"], "absent")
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


class TestAvailabilitySdrRete(unittest.TestCase):
    """SDR esterno/IP (device adsb) e niente mascheramento da interfaces.*."""

    ADSB = {"devices": [{"name": "ADSB", "type": "adsb", "host": "192.168.1.23",
                         "port": 30005, "web_port": 8080}]}

    def test_adsb_con_sdr_locale(self):
        """Interfaccia SDR attiva (default) -> tool ADS-B disponibile (ricezione locale 1090)."""
        self.assertEqual(acts()["adsb"]["state"], "ready")

    def test_adsb_senza_feed_senza_sdr(self):
        """Né feed online né SDR locale attiva -> tool ADS-B non disponibile."""
        cfg = C.deep_merge(C.DEFAULTS, {"interfaces": {"sdr": False}})
        self.assertEqual(acts(cfg=cfg)["adsb"]["state"], "absent")

    def test_adsb_feed_online_basta(self):
        """Feed online registrato (USO FEED) -> ADS-B disponibile anche con SDR locale spenta."""
        cfg = C.deep_merge(C.DEFAULTS, {"adsb": {"host": "192.168.1.23", "port": 30003},
                                        "interfaces": {"sdr": False}})
        self.assertEqual(acts(cfg=cfg)["adsb"]["state"], "ready")

    def test_adsb_local_richiede_dongle(self):
        """ADS-B 1090 locale: serve SDR attiva + dongle locale."""
        self.assertEqual(acts(hw={"sdr": True})["adsb_local"]["state"], "ready")
        self.assertEqual(acts(hw={"sdr": False})["adsb_local"]["state"], "absent")
        cfg = C.deep_merge(C.DEFAULTS, {"interfaces": {"sdr": False}})
        self.assertEqual(acts(cfg=cfg)["adsb_local"]["state"], "absent")

    def test_sdr_via_ip(self):
        """SDR via IP (sdr.tcp_host): RTL433/GQRX disponibili anche senza dongle USB."""
        cfg = C.deep_merge(C.DEFAULTS, {"sdr": {"tcp_host": "192.168.1.50", "tcp_port": 1234}})
        a = acts(cfg=cfg, hw={"sdr": False})
        self.assertEqual(a["rtl433"]["state"], "ready")
        self.assertEqual(a["gqrx"]["state"], "ready")

    def test_hw_audio_richiede_digirig(self):
        """hw()['audio'] e' vero solo con Digirig/CM108, non con una scheda audio qualsiasi."""
        with mock.patch.object(hardware, "cm108_devices", return_value=[]), \
                mock.patch.object(hardware, "audio_cards", return_value=[{"plughw": "plughw:0,3"}]), \
                mock.patch.object(availability, "_sdr_entries", return_value=[]), \
                mock.patch.object(availability, "_which", return_value=None), \
                mock.patch("packetradio.core.rnode.find_port", return_value=None), \
                mock.patch("packetradio.core.gps.gps_tty", return_value=None), \
                mock.patch("packetradio.core.gps.gpsd_running", return_value={"pids": []}):
            self.assertFalse(availability.hw()["audio"])
        with mock.patch.object(hardware, "cm108_devices", return_value=[{"plughw": "plughw:1,0"}]), \
                mock.patch.object(availability, "_sdr_entries", return_value=[]), \
                mock.patch.object(availability, "_which", return_value=None), \
                mock.patch("packetradio.core.rnode.find_port", return_value=None), \
                mock.patch("packetradio.core.gps.gps_tty", return_value=None), \
                mock.patch("packetradio.core.gps.gpsd_running", return_value={"pids": []}):
            self.assertTrue(availability.hw()["audio"])

    def test_interfaces_off_maschera(self):
        """interfaccia non attivata (interfaces.*=false) -> tool dipendenti grigi."""
        cfg = C.deep_merge(C.DEFAULTS, {"interfaces": {"audio": False, "sdr": False,
                                                       "rnode": False, "gps": False}})
        a = acts(cfg=cfg)
        for k in ("dw_aprs", "fldigi", "rtl433", "rnode_tnc", "gpsd", "ptt_test"):
            self.assertEqual(a[k]["state"], "absent", k)

    def test_interfaces_on_tools_attivi(self):
        a = acts()
        for k in ("dw_aprs", "fldigi", "rtl433", "rnode_tnc", "gpsd"):
            self.assertNotEqual(a[k]["state"], "absent", k)

    def test_hw_assente_resta_grigio(self):
        a = acts(hw={"audio": False, "sdr": False, "rnode": False, "gps": False})
        for k in ("dw_aprs", "fldigi", "rtl433", "rnode_tnc", "gpsd"):
            self.assertEqual(a[k]["state"], "absent", k)


class TestRnodeModalita(unittest.TestCase):
    """Modalità RNode mutuamente esclusive (TNC/NORMAL/WIFI/BT)."""

    def test_nessuna_modalita(self):
        a = acts()
        for k in ("rnode_tnc", "rnode_normal", "rnode_wifi", "rnode_bt"):
            self.assertEqual(a[k]["state"], "ready", k)

    def test_tnc_attivo_esclude_le_altre(self):
        cfg = C.deep_merge(C.DEFAULTS, {"rnode": {"mode": "tnc"}})
        a = acts(cfg=cfg)
        self.assertEqual(a["rnode_tnc"]["state"], "active")
        for k in ("rnode_normal", "rnode_wifi", "rnode_bt"):
            self.assertEqual(a[k]["state"], "absent", k)

    def test_bt_attivo_esclude_le_altre(self):
        cfg = C.deep_merge(C.DEFAULTS, {"rnode": {"mode": "bt"}})
        a = acts(cfg=cfg)
        self.assertEqual(a["rnode_bt"]["state"], "active")
        for k in ("rnode_tnc", "rnode_normal", "rnode_wifi"):
            self.assertEqual(a[k]["state"], "absent", k)

    def test_senza_rnode_tutte_assenti(self):
        a = acts(hw={"rnode": False})
        for k in ("rnode_tnc", "rnode_normal", "rnode_wifi", "rnode_bt"):
            self.assertEqual(a[k]["state"], "absent", k)


class TestIfaceDevices(unittest.TestCase):
    """Hardware per interfaccia: istanze con nome esatto (audio/rnode/gps/sdr) + in uso."""

    IFS = {
        "audio": [{"id": 0, "dev": "plughw:1,0", "name": "USB Audio", "digirig": True},
                  {"id": 1, "dev": "plughw:2,0", "name": "Onboard", "digirig": False}],
        "rnode": [{"id": 0, "dev": "/dev/ttyACM0", "name": None}],
        "gps": [{"id": 0, "dev": "/dev/ttyACM1", "name": None}],
        "sdr": [{"id": 0, "dev": "sdr0", "name": None}],
    }
    USB = {"/dev/ttyACM0": "10c4:ea60", "/dev/ttyACM1": "1546:01a9"}
    SDRS = [{"vidpid": "0bda:2838", "desc": "Realtek RTL2838 DVB-T"}]

    def devs(self, ifaces=None, cfg=None, sc=False, sdr_app=None, **kw):
        st = _st(**kw)
        with mock.patch.object(availability, "ifaces_cached",
                               return_value=self.IFS if ifaces is None else ifaces), \
                mock.patch.object(hardware, "usb_tty_map", return_value=self.USB), \
                mock.patch.object(availability, "_sdr_entries", return_value=self.SDRS), \
                mock.patch.object(status, "collect", return_value=st), \
                mock.patch.object(availability, "_running_x",
                                  side_effect=lambda n: bool(sc and n == "fldigi")
                                  or (n == sdr_app)), \
                mock.patch.object(sdr, "sdr_user", return_value=sdr_app):
            return availability.iface_devices(cfg or CFG, st=st)

    def test_label_hardware_esatto(self):
        d = self.devs()
        self.assertEqual(d["audio"]["instances"][0]["label"], "Digirig [plughw:1,0]")
        self.assertEqual(d["audio"]["instances"][1]["label"], "Onboard [plughw:2,0]")
        self.assertEqual(d["rnode"]["instances"][0]["label"], "/dev/ttyACM0 (10c4:ea60 · CP210x)")
        self.assertEqual(d["gps"]["instances"][0]["label"], "/dev/ttyACM1 (1546:01a9 · u-blox 9)")
        self.assertEqual(d["sdr"]["instances"][0]["label"],
                         "0bda:2838 Realtek RTL2838 DVB-T")
        self.assertEqual(d["audio"]["count"], 2)

    def test_selezione_istanza(self):
        d = self.devs()
        self.assertEqual(d["audio"]["selected"], 0)
        cfg = C.deep_merge(C.DEFAULTS, {"iface_sel": {"audio": 1}})
        self.assertEqual(self.devs(cfg=cfg)["audio"]["selected"], 1)

    def test_in_uso(self):
        self.assertTrue(self.devs(dw=True)["audio"]["running"])
        self.assertTrue(self.devs(sc=True)["audio"]["running"])
        self.assertTrue(self.devs(gpsd=True)["gps"]["running"])
        self.assertTrue(self.devs(sdr_app="rtl_433")["sdr"]["running"])
        self.assertTrue(self.devs(rnsd=True)["rnode"]["running"])
        self.assertFalse(self.devs()["audio"]["running"])

    def test_rnode_in_uso_solo_con_rnsd_e_presente(self):
        self.assertFalse(
            self.devs(ifaces=dict(self.IFS, rnode=[]), rnsd=True)["rnode"]["running"])

    def test_sdr_solo_usb(self):
        """L'interfaccia SDR contiene solo dongle USB; i device di rete stanno in `services`."""
        with mock.patch.object(availability, "_sdr_entries",
                               return_value=[{"vidpid": "0bda:2838", "desc": "Realtek"}]), \
                mock.patch.object(availability, "hw", return_value={
                    "audio": True, "rnode": True, "gps": True, "sdr": True}), \
                mock.patch("packetradio.core.hardware.audio_cards", return_value=[]), \
                mock.patch("packetradio.core.rnode.find_port", return_value="/dev/ttyACM0"), \
                mock.patch("packetradio.core.gps.gps_tty", return_value="/dev/ttyACM1"), \
                mock.patch("packetradio.core.gps.gpsd_running", return_value={"pids": []}), \
                mock.patch("packetradio.core.sdr.sdr_user", return_value=None):
            ifs = availability.enumerate_ifaces({"devices": [
                {"name": "ADSB", "type": "adsb", "host": "192.168.1.23"}]})
        self.assertEqual(len(ifs["sdr"]), 1)
        self.assertEqual(ifs["sdr"][0]["vidpid"], "0bda:2838")
        self.assertNotIn("net", ifs["sdr"][0])

    def test_assente(self):
        d = self.devs(ifaces={"audio": [], "rnode": [], "gps": [], "sdr": []})
        for k in ("audio", "rnode", "gps", "sdr"):
            self.assertFalse(d[k]["present"], k)
            self.assertEqual(d[k]["instances"], [], k)
            self.assertFalse(d[k]["running"], k)

    def test_vidpid_assente_fallback_dev(self):
        with mock.patch.object(availability, "ifaces_cached", return_value=self.IFS), \
                mock.patch.object(hardware, "usb_tty_map", return_value={}), \
                mock.patch.object(availability, "_sdr_entries", return_value=[]), \
                mock.patch.object(status, "collect", return_value=_st()), \
                mock.patch.object(availability, "_running_x", return_value=False), \
                mock.patch.object(sdr, "sdr_user", return_value=None):
            d = availability.iface_devices(CFG, st=_st())
        self.assertEqual(d["rnode"]["instances"][0]["label"], "/dev/ttyACM0")
        self.assertEqual(d["sdr"]["instances"][0]["label"], "sdr0")


if __name__ == "__main__":
    unittest.main()
