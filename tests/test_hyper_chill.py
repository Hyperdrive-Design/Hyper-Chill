import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Supply Klipper's fan interface in the absence of printer hardware.
package = types.ModuleType("test_klipper_extras")
package.__path__ = []
sys.modules[package.__name__] = package
package.fan = types.ModuleType(package.__name__ + ".fan")
sys.modules[package.fan.__name__] = package.fan
spec = importlib.util.spec_from_file_location(
    package.__name__ + ".hyper_chill", ROOT / "hyper_chill.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Config:
    def __init__(self, settings):
        self.settings = settings
        self.printer = Mock()
        self.configfile = Mock()
        self.configfile.status_raw_config = {}
        self.printer.lookup_object.side_effect = (
            lambda name, default=None: self.configfile if name == 'configfile'
            else default)
        self.printer.get_reactor.return_value.monotonic.return_value = 100.
        self.printer.get_reactor.return_value.NEVER = float("inf")
        self.sensor = Mock()
        self.sensor.get_report_time_delta.return_value = 1.
        self.printer.load_object.return_value.setup_sensor.return_value = self.sensor

    def get_printer(self):
        return self.printer

    def get_name(self):
        return "hyper_chill electronics"

    def getfloat(self, name, default=None, **limits):
        value = self.settings.get(name, default)
        if value is None:
            raise ValueError(name)
        for key, bound in limits.items():
            valid = {
                "minval": value >= bound, "maxval": value <= bound,
                "above": value > bound, "below": value < bound,
            }[key]
            if not valid:
                raise ValueError(name)
        return value

    error = staticmethod(ValueError)


class HyperChillTests(unittest.TestCase):
    def setup_controller(self, **changes):
        settings = dict(min_temp=0., max_temp=100., start_temp=35.,
                        full_speed_temp=65., min_speed=.3, max_speed=1.)
        settings.update(changes)
        config = Config(settings)
        package.fan.Fan = Mock()
        fan = package.fan.Fan.return_value
        fan.get_mcu.return_value.estimated_print_time.return_value = 100.
        fan.get_status.return_value = {"speed": .65, "rpm": None}
        controller = module.load_config_prefix(config)
        return config, controller, fan

    def test_linear_curve_and_clamping(self):
        _, controller, _ = self.setup_controller()
        for temp, expected in [(10, .3), (35, .3), (42.5, .475),
                               (50, .65), (57.5, .825), (65, 1.), (99, 1.)]:
            with self.subTest(temp=temp):
                self.assertAlmostEqual(controller.speed_for_temperature(temp),
                                       expected)

    def test_custom_cap_and_zero_floor(self):
        _, controller, _ = self.setup_controller(min_speed=0., max_speed=.8)
        self.assertEqual(controller.speed_for_temperature(20), 0.)
        self.assertAlmostEqual(controller.speed_for_temperature(50), .4)
        self.assertEqual(controller.speed_for_temperature(80), .8)

    def test_startup_kickstart_holds_full_power_before_curve(self):
        _, controller, fan = self.setup_controller(
            max_speed=.8, kick_start_time=2.)
        controller.handle_ready()
        fan.set_speed.assert_called_once_with(value=1., print_time=100.1)
        controller.reactor.monotonic.return_value = 100.5
        controller.temperature_callback(100.5, 20.)
        self.assertEqual(controller.temperature, 20.)
        self.assertEqual(controller.last_sample, 100.5)
        self.assertEqual(fan.set_speed.call_count, 1)
        controller.temperature_callback(101.1, 20.)
        fan.set_speed.assert_called_with(value=.3, print_time=102.1)

    def test_zero_kickstart_disables_full_power_startup_pulse(self):
        _, controller, fan = self.setup_controller(
            max_speed=.8, kick_start_time=0.)
        controller.handle_ready()
        fan.set_speed.assert_called_once_with(value=.8, print_time=100.1)
        controller.temperature_callback(100.1, 20.)
        fan.set_speed.assert_called_with(value=.3, print_time=101.1)

    def test_startup_callback_and_status(self):
        config, controller, fan = self.setup_controller()
        package.fan.Fan.assert_called_once_with(config, default_shutdown_speed=1.)
        config.sensor.setup_minmax.assert_called_once_with(0., 100.)
        config.sensor.setup_callback.assert_called_once_with(
            controller.temperature_callback)
        controller.temperature_callback(99., 50.)
        fan.set_speed.assert_not_called()
        controller.handle_ready()
        fan.set_speed.assert_called_once_with(value=1., print_time=100.1)
        controller.temperature_callback(101., 50.)
        self.assertAlmostEqual(fan.set_speed.call_args.kwargs['value'], .65)
        self.assertEqual(fan.set_speed.call_args.kwargs['print_time'], 102.)
        self.assertEqual(controller.get_status(101.)["temperature"], 50.)
        controller.temperature_callback(102., 50.)
        self.assertEqual(fan.set_speed.call_count, 2)

    def test_mainsail_status_uses_same_fan(self):
        config, controller, fan = self.setup_controller()
        config.printer.register_event_handler.assert_any_call(
            'klippy:connect', controller.register_fan_status)
        controller.register_fan_status()
        config.printer.add_object.assert_called_once_with(
            'controller_fan hyper_chill_electronics', fan)
        self.assertEqual(
            config.configfile.status_raw_config,
            {'controller_fan hyper_chill_electronics': {}})
        fan.set_speed.assert_not_called()
        self.assertEqual(fan.get_status(101.)['speed'],
                         controller.get_status(101.)['speed'])

    def test_mainsail_alias_does_not_replace_existing_object(self):
        config, controller, fan = self.setup_controller()
        config.printer.lookup_object.side_effect = [Mock(), None, config.configfile]
        controller.register_fan_status()
        config.printer.add_object.assert_called_once_with(
            'controller_fan hyper_chill_electronics_2', fan)
        self.assertIn('controller_fan hyper_chill_electronics_2',
                      config.configfile.status_raw_config)

    def test_watchdog_uses_latest_sample(self):
        config, controller, _ = self.setup_controller()
        controller.handle_ready()
        controller.reactor.monotonic.return_value = 105.
        controller.temperature_callback(105., 40.)
        self.assertEqual(controller.check_sensor(110.), 115.)
        config.printer.invoke_shutdown.assert_not_called()
        self.assertEqual(controller.check_sensor(115.), float("inf"))
        config.printer.invoke_shutdown.assert_called_once()

    def test_missing_initial_sample_and_shutdown(self):
        config, controller, fan = self.setup_controller()
        controller.handle_ready()
        self.assertEqual(controller.check_sensor(110.), float("inf"))
        config.printer.invoke_shutdown.assert_called_once()
        controller.handle_shutdown()
        controller.temperature_callback(111., 40.)
        self.assertEqual(fan.set_speed.call_count, 1)

    def test_invalid_temperature(self):
        for invalid in (float("nan"), float("inf"), -1., 101.):
            with self.subTest(invalid=invalid):
                config, controller, _ = self.setup_controller()
                controller.handle_ready()
                controller.temperature_callback(101., invalid)
                config.printer.invoke_shutdown.assert_called_once()

    def test_invalid_configuration(self):
        for invalid in (dict(min_speed=.9, max_speed=.8),
                        dict(full_speed_temp=35.), dict(start_temp=-1.),
                        dict(max_speed=0.), dict(sensor_timeout=float("inf")),
                        dict(kick_start_time=float("inf")),
                        dict(kick_start_time=-1.),
                        dict(off_below=.2)):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    self.setup_controller(**invalid)


if __name__ == "__main__":
    unittest.main()
