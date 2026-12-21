import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "register_update_manager",
    Path(__file__).resolve().parents[1] / "register_update_manager.py")
updater = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(updater)
ORIGIN = "https://github.com/Hyperdrive-Design/Hyper-Chill.git"


class UpdateManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / "moonraker.conf"
        self.checkout = self.root / "Hyper-Chill"
        self.config.write_text("[server]\nport: 7125\n", encoding="utf-8")

    def test_registration_and_repeat_install(self):
        original = self.config.read_bytes()
        self.assertTrue(updater.register(self.checkout, self.config, ORIGIN))
        text = self.config.read_text()
        self.assertIn("[update_manager]\n", text)
        self.assertIn("[update_manager Hyper-Chill]", text)
        self.assertIn(f"path: {self.checkout}", text)
        self.assertIn("managed_services: klipper", text)
        backups = list(self.root.glob("moonraker.conf.hyper-chill-backup-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertFalse(updater.register(self.checkout, self.config, ORIGIN))
        self.assertEqual(self.config.read_text(), text)

    def test_preserves_active_included_updater(self):
        self.config.write_text("[server]\n[include conf.d/*.conf]\n")
        include_dir = self.root / "conf.d"
        include_dir.mkdir()
        (include_dir / "updaters.conf").write_text(
            "[update_manager]\n[update_manager hyper-chill]\npath: ~/custom\n")
        original = self.config.read_bytes()
        self.assertFalse(updater.register(self.checkout, self.config, ORIGIN))
        self.assertEqual(self.config.read_bytes(), original)

    def test_existing_base_section_not_duplicated(self):
        self.config.write_text("[server]\n[update_manager]\n")
        updater.register(self.checkout, self.config, ORIGIN)
        self.assertEqual(self.config.read_text().count("[update_manager]"), 1)

    def test_active_print_prevents_reload(self):
        with patch.dict("os.environ", {"HYPER_CHILL_MOONRAKER_URL": "http://example.test"}):
            with patch.object(updater, "api", side_effect=[
                    {"version_info": {}},
                    {"status": {"print_stats": {"state": "printing"},
                                "virtual_sdcard": {"is_active": True}}}]) as api:
                updater.reload_moonraker(self.config)
                self.assertEqual(api.call_count, 2)

    def test_idle_restart_and_registration(self):
        with patch.dict("os.environ", {"HYPER_CHILL_MOONRAKER_URL": "http://example.test"}):
            with patch.object(updater, "api", side_effect=[
                    {"version_info": {}},
                    {"status": {"print_stats": {"state": "standby"},
                                "virtual_sdcard": {"is_active": False}}},
                    "ok", {"version_info": {"Hyper-Chill": {}}}]) as api:
                with patch.object(updater.time, "sleep"):
                    updater.reload_moonraker(self.config)
                api.assert_any_call("http://example.test", "/server/restart", "POST")

    def test_busy_update_manager_prevents_reload(self):
        with patch.dict("os.environ", {"HYPER_CHILL_MOONRAKER_URL": "http://example.test"}):
            with patch.object(updater, "api", return_value={
                    "version_info": {}, "busy": True}) as api:
                updater.reload_moonraker(self.config)
                api.assert_called_once_with("http://example.test", "/machine/update/status")


if __name__ == "__main__":
    unittest.main()
