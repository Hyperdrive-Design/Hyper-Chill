#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
klipper_dir="${1:-$HOME/klipper}"
source_file="$root/hyper_chill.py"
target="$klipper_dir/klippy/extras/hyper_chill.py"
moonraker_config="${2:-}"

if [[ ! -f "$klipper_dir/klippy/extras/fan.py" ]]; then
    echo "Klipper not found at $klipper_dir. Supply its checkout path." >&2
    exit 1
fi
if [[ -L "$target" && "$(readlink "$target")" == "$source_file" ]]; then
    echo "Hyper-Chill is already installed."
elif [[ -e "$target" || -L "$target" ]]; then
    echo "An existing Hyper-Chill file is present at $target. Inspect it before replacing it." >&2
    exit 1
else
    ln -s "$source_file" "$target"
    echo "Installed Hyper-Chill at $target"
fi

if [[ -z "$moonraker_config" ]]; then
    for candidate in "$HOME/printer_data/config/moonraker.conf" \
                     "$HOME/klipper_config/moonraker.conf" \
                     "$HOME/moonraker.conf"; do
        if [[ -f "$candidate" ]]; then
            moonraker_config="$candidate"
            break
        fi
    done
fi

if [[ -n "$moonraker_config" ]]; then
    python3 "$root/register_update_manager.py" "$root" "$moonraker_config"
else
    echo "Moonraker configuration not found. Supply its path as the second argument to enable Update Manager."
fi
echo "Add your [hyper_chill name] configuration, then restart Klipper from your UI."
