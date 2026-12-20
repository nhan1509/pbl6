#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
venv_dir="$root_dir/.venv-vision"
check_imports='import cv2, libcamera, picamera2; print(f"event=setup_complete opencv={cv2.__version__} picamera2={picamera2.__file__}")'

if /usr/bin/python3 -c "$check_imports" >/dev/null 2>&1; then
    printf '%s\n' '----' 'event=setup_step step=reuse_system_camera_stack'
else
    if ! command -v apt-get >/dev/null || ! command -v apt-cache >/dev/null; then
        printf '%s\n' '----' 'event=setup_failed reason="Requires Raspberry Pi OS or Debian with APT"' >&2
        exit 1
    fi

    apt_admin=()
    if (( EUID != 0 )); then
        apt_admin=(sudo)
    fi

    printf '%s\n' '----' 'event=setup_step step=apt_update'
    if ! "${apt_admin[@]}" apt-get --error-on=any update; then
        printf '%s\n' '----' 'event=setup_failed step=apt_update' \
            'Check network access, DNS and system time on the Pi before retrying.' >&2
        exit 1
    fi

    packages=(python3-picamera2 python3-libcamera python3-opencv python3-venv)
    for package in "${packages[@]}"; do
        if ! apt-cache show "$package" >/dev/null 2>&1; then
            printf '%s\n' '----' "event=setup_failed package=$package" \
                'Use a Raspberry Pi OS image or a Debian installation with compatible Pi camera packages.' >&2
            exit 1
        fi
    done

    printf '%s\n' '----' 'event=setup_step step=install_system_packages'
    if ! "${apt_admin[@]}" apt-get install --no-remove --no-install-recommends -y "${packages[@]}"; then
        printf '%s\n' '----' 'event=setup_failed step=install_system_packages' \
            'Review the APT error and proposed package changes before retrying.' >&2
        exit 1
    fi
fi

printf '%s\n' '----' 'event=setup_step step=create_venv'
/usr/bin/python3 -m venv --system-site-packages --without-pip "$venv_dir"
"$venv_dir/bin/python" -c "$check_imports"
