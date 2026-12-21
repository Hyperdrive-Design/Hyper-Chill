# Hyper-Chill: linear temperature-controlled cooling for Klipper
# Copyright (C) 2026 Hyperdrive Design
# SPDX-License-Identifier: GPL-3.0-only
import math

from . import fan


class HyperChill:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.name = config.get_name()
        self.min_temp = config.getfloat('min_temp', minval=-273.15)
        self.max_temp = config.getfloat('max_temp', above=self.min_temp)
        self.start_temp = config.getfloat(
            'start_temp', minval=self.min_temp, below=self.max_temp)
        self.full_speed_temp = config.getfloat(
            'full_speed_temp', above=self.start_temp, maxval=self.max_temp)
        self.min_speed = config.getfloat('min_speed', 0.3,
                                         minval=0., maxval=1.)
        self.max_speed = config.getfloat('max_speed', 1.,
                                         above=0., maxval=1.)
        if self.min_speed > self.max_speed:
            raise config.error('Hyper-Chill min_speed must be <= max_speed')
        settings = (self.min_temp, self.max_temp, self.start_temp,
                    self.full_speed_temp, self.min_speed, self.max_speed)
        if not all(math.isfinite(value) for value in settings):
            raise config.error('Hyper-Chill settings must be finite numbers')
        off_below = config.getfloat('off_below', 0., minval=0., maxval=1.)
        if off_below != 0.:
            raise config.error('Hyper-Chill requires off_below: 0')
        self.kick_start_time = config.getfloat('kick_start_time', 0.1,
                                               minval=0.)
        if not math.isfinite(self.kick_start_time):
            raise config.error('Hyper-Chill kick_start_time must be finite')

        self.fan = fan.Fan(config, default_shutdown_speed=1.)
        heaters = self.printer.load_object(config, 'heaters')
        self.sensor = heaters.setup_sensor(config)
        self.sensor.setup_minmax(self.min_temp, self.max_temp)
        self.sensor.setup_callback(self.temperature_callback)
        heaters.register_sensor(config, self)
        self.report_delay = self.sensor.get_report_time_delta()
        self.sensor_timeout = config.getfloat(
            'sensor_timeout', max(10., 5. * self.report_delay),
            above=self.report_delay)
        if not math.isfinite(self.sensor_timeout):
            raise config.error('Hyper-Chill sensor_timeout must be finite')

        self.temperature = 0.
        self.requested_speed = None
        self.last_sample = None
        self.startup_kick_until = 0.
        self.ready = False
        self.watchdog = self.reactor.register_timer(self.check_sensor)
        self.printer.register_event_handler('klippy:connect',
                                            self.register_fan_status)
        self.printer.register_event_handler('klippy:ready', self.handle_ready)
        self.printer.register_event_handler('klippy:shutdown',
                                            self.handle_shutdown)

    def register_fan_status(self):
        # Standard controller_fan names expose the same read-only fan status.
        # KlipperScreen additionally discovers fans through configfile.config.
        group = '_'.join(self.name.split()[1:])
        base = 'controller_fan hyper_chill_' + group
        name = base
        suffix = 2
        while self.printer.lookup_object(name, None) is not None:
            name = '%s_%d' % (base, suffix)
            suffix += 1
        self.printer.add_object(name, self.fan)
        # Configuration validation is complete at klippy:connect. Publish an
        # empty virtual section in the status snapshot, not the actual config.
        # Omitting max_power avoids a second speed scaling in KlipperScreen.
        configfile = self.printer.lookup_object('configfile')
        configfile.status_raw_config[name] = {}

    def speed_for_temperature(self, temperature):
        fraction = (temperature - self.start_temp) / (
            self.full_speed_temp - self.start_temp)
        fraction = max(0., min(1., fraction))
        return self.min_speed + fraction * (self.max_speed - self.min_speed)

    def set_speed(self, speed, print_time):
        if speed != self.requested_speed:
            # Keyword arguments also support the older Fan.set_speed signature.
            self.fan.set_speed(value=speed, print_time=print_time)
            self.requested_speed = speed

    def handle_ready(self):
        now = self.reactor.monotonic()
        self.ready = True
        self.last_sample = now
        print_time = self.fan.get_mcu().estimated_print_time(now) + 0.1
        # Give every fan a full-power startup pulse, even when the normal
        # temperature curve is capped below full PWM. Fan handles subsequent
        # stopped-to-running kick starts through its native request queue.
        self.startup_kick_until = print_time + self.kick_start_time
        startup_speed = 1. if self.kick_start_time else self.max_speed
        self.set_speed(startup_speed, print_time)
        self.reactor.update_timer(self.watchdog, now + self.sensor_timeout)

    def handle_shutdown(self):
        self.ready = False
        self.reactor.update_timer(self.watchdog, self.reactor.NEVER)

    def temperature_callback(self, read_time, temperature):
        if not self.ready:
            return
        if (not math.isfinite(temperature) or
                not self.min_temp <= temperature <= self.max_temp):
            self.printer.invoke_shutdown(
                '%s: invalid temperature' % self.name)
            return
        self.temperature = temperature
        self.last_sample = self.reactor.monotonic()
        speed_time = read_time + self.report_delay
        # Continue recording sensor readings while the initial pulse runs.
        # A quick first reading must not shorten the configured kick start.
        if self.kick_start_time and speed_time < self.startup_kick_until:
            return
        self.set_speed(self.speed_for_temperature(temperature), speed_time)

    def check_sensor(self, eventtime):
        if not self.ready:
            return self.reactor.NEVER
        deadline = self.last_sample + self.sensor_timeout
        if eventtime >= deadline:
            self.printer.invoke_shutdown(
                '%s: temperature sensor stopped reporting' % self.name)
            return self.reactor.NEVER
        return deadline

    def get_temp(self, eventtime):
        return self.temperature, 0.

    def get_status(self, eventtime):
        status = self.fan.get_status(eventtime)
        status.update(temperature=round(self.temperature, 2),
                      requested_speed=self.requested_speed or 0.,
                      min_speed=self.min_speed, max_speed=self.max_speed,
                      start_temp=self.start_temp,
                      full_speed_temp=self.full_speed_temp)
        return status

    def stats(self, eventtime):
        return False, '%s: temp=%.1f' % (self.name, self.temperature)


def load_config_prefix(config):
    return HyperChill(config)
