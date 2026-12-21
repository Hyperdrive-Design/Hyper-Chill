# Hyper-Chill

**Temperature-controlled electronics cooling for Klipper, by Hyperdrive Design.**

Hyper-Chill automatically increases the speed of one or more controller fans as temperature rises. It supports configurable linear fan curves, multiple PWM pins, independent cooling groups, MCU and Raspberry Pi temperature sensors, live fan speed display in Mainsail and KlipperScreen, and automatic Moonraker Update Manager registration.

## How it works

The example below runs the fans at 30% at or below 35°C and increases smoothly to 100% at 65°C.

| Temperature | Requested speed |
| --- | ---: |
| 25°C | 30% |
| 35°C | 30% |
| 42.5°C | 47.5% |
| 50°C | 65% |
| 57.5°C | 82.5% |
| 65°C and above | 100% |

The curve operates continuously while Klipper is ready, including when idle. Below start_temp the requested speed stays at min_speed; at and above full_speed_temp it stays at max_speed. Hyper-Chill supplies a full-power startup kick-start before following the temperature curve. Klipper provides PWM handling and kick-starts when stopped fans turn on again. Hyper-Chill's default shutdown speed is full permitted PWM. Invalid sensor readings or a missing sensor report trigger a Klipper shutdown.

### Fan kick-start

When Klipper becomes Ready, Hyper-Chill powers the fans at full permitted PWM for at least the configured kick_start_time. It then resumes the temperature curve as soon as a valid sensor report arrives. For example, a 40% minimum with a 0.5-second kick-start will start the fans at 100% PWM when max_power is 1.00, then reduce the speed to 40% if the temperature calls for the minimum.

```ini
min_speed: 0.40
max_speed: 1.00
max_power: 1.00
kick_start_time: 0.5
```

Place these options inside your Hyper-Chill section. A longer kick-start, such as 1.0 second, can help fans that take more time to spin up. Set kick_start_time to 0 to disable the extra full-power pulse; the startup request then uses max_speed until the first valid temperature reading. When min_speed is zero and the fans later turn on again, Klipper's native kick-start also applies. Kick-start may temporarily exceed the normal max_speed limit while remaining within max_power.

## Requirements

- A Klipper or Kalico host with SSH access, Git, Python 3.8 or newer for the installer, and a standard Klipper checkout.
- At least one PWM-capable controller fan output and a supported temperature sensor.
- Moonraker for Mainsail's live fan display and Update Manager integration.

Development targets upstream Klipper's fan and sensor interfaces, including the fan-call signature used by Klipper v0.12.0. Live printer tests have passed on Kalico v2026.12.00-0 (122c70c8) and v2026.12.00-1 (d13618c6). Other firmware versions and hardware combinations may require validation.

## Installation

1. Back up your printer configuration. Ensure the printer is idle and cool.
2. SSH into the Klipper host and run:

   ```bash
   cd ~
   git clone https://github.com/Hyperdrive-Design/Hyper-Chill.git
   cd Hyper-Chill
   bash install.sh
   ```

   The installer links Hyper-Chill into Klipper's extras directory and preserves existing unrelated files. On an official Hyper-Chill Git checkout with a Moonraker configuration present, it registers the GitHub updater automatically, backing up the Moonraker configuration before the change. Repeat installations recognize the existing link and any existing updater section, including sections in active configuration includes. An installation without Moonraker still supports Klipper fan control.

   For a Klipper installation outside the usual checkout, run `bash install.sh /path/to/klipper`. For a custom Moonraker configuration, pass its path as the second argument, for example `bash install.sh /path/to/klipper /path/to/moonraker.conf`.

   The installer searches for `moonraker.conf` in `~/printer_data/config/`, `~/klipper_config/` and the home directory, in that order. On standard installations it attempts to reload Moonraker through its local API when there is no active print or update. For a custom instance, specify `HYPER_CHILL_MOONRAKER_URL=http://127.0.0.1:PORT` when running the script, replacing PORT with the correct port. If automatic reload is unavailable or the printer is busy, the installer saves the entry and displays a message to restart Moonraker when idle.

3. Open your printer configuration. Comment out the old electronics fan sections that own the same outputs and any delayed G-code or macros that control those fans. Leave unrelated part-cooling and hotend fans configured normally. If an existing temperature sensor reads the same physical sensor, move its sensor settings into Hyper-Chill and remove the duplicate section, or preserve its display using the example below. Update any macros referencing the old objects.
4. Add the following example, changing the pin and sensor settings to suit your hardware.

   ```ini
   [hyper_chill electronics]
   pin: PB15
   sensor_type: temperature_mcu
   sensor_mcu: mcu
   min_temp: 0
   max_temp: 100
   start_temp: 35
   full_speed_temp: 65
   min_speed: 0.30
   max_speed: 1.00
   kick_start_time: 0.5
   ```

   PB15 is an example. Verify your board pinout, fan electrical ratings and appropriate temperature limits. For a host CPU or external thermistor, use the corresponding Klipper sensor configuration.

5. Save and restart Klipper. Confirm it returns to Ready and the fan spins. Observe temperature and speed during an idle-to-warm test before printing.
6. Open the Mainsail Dashboard and locate the Hyper-Chill group in Miscellaneous to monitor its speed. In KlipperScreen, open the Fan panel. Under Mainsail's Machine → Update Manager, verify that Hyper-Chill appears as an updateable component.

## Multiple fan pins

Use Klipper's built-in multi-pin feature to send the same requested duty cycle to several fan headers. Define the multi-pin section before the fan section:

```ini
[multi_pin electronics_fans]
pins: PB15, PB2

[hyper_chill electronics]
pin: multi_pin:electronics_fans
sensor_type: temperature_mcu
sensor_mcu: mcu
min_temp: 0
max_temp: 100
start_temp: 35
full_speed_temp: 65
min_speed: 0.30
max_speed: 1.00
kick_start_time: 0.5
```

Pins may also be MCU-qualified, for example `aux:PA8`, if supported by your configuration. All pins within a group share the same fan speed. For independently controlled groups, create uniquely named Hyper-Chill sections with independent PWM outputs and temperature sensors.

### Independent cooling group on a second MCU

For example, a printer with a separate MCU named Z can add this group alongside a main-board cooling group:

```ini
[multi_pin bottom_fans]
pins: Z:gpio17, Z:gpio18

[hyper_chill bottom_fans]
pin: multi_pin:bottom_fans
sensor_type: temperature_mcu
sensor_mcu: Z
min_temp: 0
max_temp: 100
start_temp: 30
full_speed_temp: 50
min_speed: 0.40
max_speed: 1.00
kick_start_time: 0.5
```

The MCU name and pins must match your hardware. Each group has its own temperature curve, speed limits and Mainsail status entry.

### Raspberry Pi temperature

Use the host's temperature to control a cooling group by specifying `sensor_type: temperature_host`. For example:

```ini
[hyper_chill electronics]
pin: PB15
sensor_type: temperature_host
min_temp: 10
max_temp: 100
start_temp: 30
full_speed_temp: 50
min_speed: 0.50
max_speed: 1.00
max_power: 1.00
```

### Preserve an existing temperature display

If you already have a temperature sensor displayed in Mainsail, Hyper-Chill can take over the physical sensor while a virtual temperature sensor retains the original display and object name. On firmware supporting Klipper's `temperature_combined` sensor type, replace the previous temperature sensor section with an alias such as:

```ini
[temperature_sensor board_mcu]
sensor_type: temperature_combined
sensor_list: hyper_chill electronics
combination_method: max
maximum_deviation: 1
min_temp: 0
max_temp: 100
```

Use your original sensor section name and the name of your Hyper-Chill group. The sensor and temperature safety limits controlling the fans remain in the Hyper-Chill section. The example's virtual sensor allows a 0°C placeholder while the physical sensor initializes.

## Configuration reference

| Option | Default | Meaning |
| --- | --- | --- |
| `pin` | Required | PWM output or `multi_pin:name`. |
| `sensor_type` | Required | Compatible Klipper temperature sensor type. Additional options depend on sensor type. |
| `min_temp` | Required | Lowest valid sensor temperature in Celsius, at least -273.15. |
| `max_temp` | Required | Highest valid sensor temperature in Celsius, greater than min_temp. |
| `start_temp` | Required | Temperature at which speed begins increasing. Must be at least min_temp and below max_temp. |
| `full_speed_temp` | Required | Temperature at which maximum speed is reached. Must exceed start_temp and be within the valid sensor range. |
| `min_speed` | 0.30 | Minimum requested fan speed, 0 to 1. |
| `max_speed` | 1.00 | Maximum requested speed, greater than zero and at least min_speed. |
| `sensor_timeout` | Greater of 10 s and five report intervals | Maximum time without a sensor report before Klipper shuts down. A custom value must exceed the sensor's report interval. |
| `max_power` | 1.00 | Native fan PWM power limit. Set to 1.00 to allow full PWM at max_speed of 1.00. |
| `kick_start_time` | 0.10 s | Minimum duration of full permitted PWM at startup. Also used by native fan handling when a stopped fan starts or speed increases substantially. Set to zero to disable the extra pulse. |
| `shutdown_speed` | 1.00 | PWM requested during MCU shutdown, subject to max_power and hardware behavior. |
| `cycle_time` | 0.010 s | PWM cycle time. |
| `hardware_pwm` | False | Use MCU hardware PWM if available. |
| `off_below` | 0.00 | Must remain zero to preserve the minimum of the curve. |
| `tachometer_pin` | None | Optional fan tachometer input. |
| `tachometer_ppr` | 2 | Tachometer pulses per revolution when enabled. |
| `tachometer_poll_interval` | 0.0015 s | Tachometer input polling interval. |
| `enable_pin` | None | Optional auxiliary fan enable output. |

The native Klipper fan options for tachometer and enable pins are supported. One tachometer measures a single fan. Auxiliary enable wiring can affect shutdown cooling.

Choose a minimum speed that keeps every attached fan spinning reliably. A zero minimum allows the fans to stop below the start temperature. Kick-start and shutdown can temporarily exceed the normal curve cap, up to max_power. Set max_power to 1.0 and leave any firmware-specific minimum PWM scaling at its default to make the requested speeds correspond to the steady-state PWM duty cycle.

## Monitoring and tuning

Each Hyper-Chill cooling group appears as a read-only fan in the Mainsail Dashboard's Miscellaneous panel and the KlipperScreen **Fan** panel. For example, `[hyper_chill electronics]` also exposes `controller_fan hyper_chill_electronics` as a virtual fan entry. The percentage uses the native fan class's live speed field and updates automatically. KlipperScreen discovers the virtual fan through Klipper's reported configuration, without an additional physical fan configuration. Every output in a multi-pin group shares its displayed speed, and RPM is reported by the status object when a tachometer is configured. If the generated status object name already exists, Hyper-Chill appends a numeric suffix to avoid replacing the existing object.

If KlipperScreen reconnects before Klipper finishes loading the virtual fan entries, restart KlipperScreen after Klipper returns to Ready, then reopen the Fan panel. On a standard systemd installation, the touchscreen service can be restarted through SSH with `sudo systemctl restart KlipperScreen`.

Hyper-Chill registers its temperature sensor with Klipper. The example exposes the object `hyper_chill electronics` with temperature, requested_speed, speed, rpm, start_temp, full_speed_temp, min_speed and max_speed status fields. Kalico also reports native fan power and value fields. The requested_speed is the calculated curve output; the speed field is the native fan status, which may reflect PWM scaling or kick-start behavior. Moonraker users can query both the cooling group and its Mainsail status alias:

```text
http://PRINTER-IP/printer/objects/query?hyper_chill%20electronics&controller_fan%20hyper_chill_electronics
```

Klipper macros can wait for its temperature:

```gcode
TEMPERATURE_WAIT SENSOR="hyper_chill electronics" MAXIMUM=50
```

To tune the fan, edit start_temp, full_speed_temp, min_speed and max_speed in your configuration and restart Klipper while idle. Choose a sensor representative of the components you are cooling. An MCU internal temperature measures the MCU itself and may differ from driver or enclosure temperatures.

## Verification checklist

- Confirm every fan spins at startup.
- With the board cool, confirm fans maintain the chosen minimum without stalling.
- Observe an ordinary warm-up and verify the requested speed increases, reaching its cap when applicable. Restore your usual settings if you temporarily lower a curve temperature for testing.
- Verify that fans continue cooling after a print ends as needed.
- Check the Klipper log for configuration or sensor errors.
- Confirm the shutdown behavior of your board in a controlled idle test.

## Update

### Mainsail or Fluidd Update Manager

The installer automatically creates this entry in Moonraker. Existing installations can run `bash install.sh` again after pulling the latest checkout. If you prefer to configure Update Manager manually, add the following section to `moonraker.conf`, and add a base `[update_manager]` section if it is absent:

```ini
[update_manager Hyper-Chill]
type: git_repo
channel: dev
path: ~/Hyper-Chill
origin: https://github.com/Hyperdrive-Design/Hyper-Chill.git
primary_branch: main
is_system_service: False
managed_services: klipper
```

If you cloned Hyper-Chill into another directory, adjust the path to match its checkout. Restart Moonraker if the installer did not reload it, then open **Machine → Update Manager** in Mainsail. Hyper-Chill appears as a separate GitHub-managed extension. Refresh updates and select Hyper-Chill when a new version is available. The dev channel follows the repository's main branch. Perform the update while the printer is idle because Moonraker restarts Klipper to load the updated extension.

### Manual update

When the printer is idle:

```bash
cd ~/Hyper-Chill
git pull --ff-only
```

Restart Klipper to load the updated extension. Adjust the checkout path if you cloned into a different directory.

## Uninstall

1. While idle, remove each Hyper-Chill section, associated virtual temperature aliases, and any multi-pin sections that are no longer used. Restore your previous fan, sensor, and fan-control macro sections.
2. Remove the symbolic link made by the installer, adjusting the Klipper path if necessary.

   ```bash
   rm ~/klipper/klippy/extras/hyper_chill.py
   ```

3. Remove the Hyper-Chill Update Manager section from `moonraker.conf` and restart Moonraker.
4. Restart Klipper and verify the original fans and sensors.

## Development and validation

Run the included software tests with Python 3:

```bash
python3 -m unittest discover -s tests -v
```

The test suite covers linear interpolation, speed limits, startup kick-start duration, disabling kick-start, callbacks, invalid temperatures, sensor timeout, configuration validation, read-only fan status alias registration and name collisions, automatic Update Manager registration, backups, repeated installation, included configs, and reload safeguards during prints and updates. The installer was also tested twice against an isolated Linux configuration to verify idempotent installation.

The following groups were tested on live printers. These pin assignments are machine-specific examples:

| Printer | Temperature source | Outputs | Tested normal curve |
| --- | --- | --- | --- |
| Hyper 2.4 (top) | Octopus MCU | PA8, PE5, PD12, PD13, PD14, PD15 | 40–100% at 30–50°C |
| Hyper 2.4 (bottom) | RP2040 Z MCU | Z:gpio17, Z:gpio18 | 40–100% at 30–50°C |
| Galaxy One | FYSETC Spider MCU | PB2 (FAN2) | 40–100% at 30–50°C |
| Galaxy Spark | Raspberry Pi host temperature | PB7, PB3, PF7 | 50–100% at 30–50°C |

Live Hyper 2.4 validation used an Octopus MCU temperature sensor with six PWM outputs grouped through Klipper multi_pin. At approximately 25°C, temporary test curves produced the expected intermediate output (70–71%) and maximum output (100%). The normal cooling curve was restored and reported its 40% minimum, with the operator observing that the top fans were running. The printer returned to Ready after each configuration restart. PWM telemetry verifies the commanded output; actual RPM remains unmeasured.

A second independent Hyper-Chill group controlled two bottom fans connected to a separate RP2040 Z MCU, using that MCU's internal temperature sensor. The bottom group passed 100% and 40% PWM tests while the top group remained at 40%. With its normal 30–50°C curve restored, the bottom group produced approximately 54–56% PWM as the Z MCU cooled through 35°C. The operator confirmed that both bottom fans were spinning. This validates two simultaneous cooling groups on separate MCUs.

Galaxy One validation used a FYSETC Spider MCU and its FAN2 output (PB2) running Kalico v2026.12.00-0 (122c70c8). The controller fans passed a 100% PWM test with physical confirmation from the operator. The restored 30–50°C curve produced approximately 89–90% PWM at 46.4–46.7°C, and the existing Spider temperature display remained available.

Galaxy Spark validation used the Raspberry Pi host temperature (`temperature_host`) to control three grouped controller fan outputs (PB7, PB3 and PF7) on a Leviathan board. The former 50% PWM power cap was raised to 100%, which the operator physically confirmed. With a 50–100% normal curve between 30°C and 50°C, the group tracked changes in the Pi temperature and requested about 63–67% PWM at 35–37°C.

Mainsail's Miscellaneous panel was visually verified on the Galaxy One and Galaxy Spark, with displayed speeds matching the respective Hyper-Chill status values. KlipperScreen's installed fan discovery and speed calculations were verified on both printers, and the live Fan panel logs confirmed the Hyper-Chill entries were added after KlipperScreen restarted. Moonraker Update Manager registration and updates were verified using the live printer APIs. Fan PWM telemetry and operator observations establish the tested behavior; measured fan RPM and long-duration cooling performance depend on the hardware and remain unmeasured on these printers.

See the [Klipper configuration reference](https://www.klipper3d.org/Config_Reference.html) for the native PWM, multi-pin and temperature sensor options and the [Moonraker update manager reference](https://moonraker.readthedocs.io/en/stable/configuration/#update_manager) for updater options.

Licensed under GPL-3.0-only. Developed by Hyperdrive Design.
