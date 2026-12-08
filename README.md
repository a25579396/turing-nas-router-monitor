# Turing 3.5" Rev.A NAS & OpenWrt Monitor

Real-time telemetry monitor for **Turing Smart Screen 3.5-inch Rev.A (`1a86:5722`)** over USB serial, displaying dual-host metrics (Linux NAS + remote OpenWrt/iStoreOS router) via a persistent `ssh -T` pipeline.

## Features
<img width="4080" height="3064" alt="PXL_20261208_194631471 MACRO_FOCUS" src="https://github.com/user-attachments/assets/293e001f-0c96-4544-9ce5-b61d285cdcdc" />
- **Partial Crop Refresh (`push_crop`)**: High-FPS (~6.5 Hz) network speed updates without full-frame flicker.
- **Sliding Window & Physical Speed Clamping**: Eliminates sampling jitter and false traffic spikes using `/proc/uptime` timestamps and interface link-speed limits.
- **180° Software Rotation**: Configured for upside-down USB port mounting (`rotate(270)` + coordinate mapping).
- **Plug-and-Play & Auto-Recovery**: Generic `udev` symlink (`/dev/ttyTuring`) + `systemd` `Restart=always` service.

## Quick Setup
1. Install upstream driver dependencies from [`turing-smart-screen-python`](https://github.com/mathoudebine/turing-smart-screen-python) into `/opt/turing-screen/`.
2. Copy `nas_monitor.py` to `/opt/turing-screen/` and adjust `ROUTER_IP` and interface names at the top of the script.
3. Install `udev` and `systemd` configs:
   ```bash
   cp 99-turing-screen.rules /etc/udev/rules.d/
   cp turing-screen.service /etc/systemd/system/
   udevadm control --reload-rules && udevadm trigger
   systemctl daemon-reload && systemctl enable --now turing-screen.service
