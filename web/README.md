# PBL6 web control

The field web interface is served by `scripts/phase8_mission.py` on the Pi at
port `8081`. It shows the Jieli line-camera preview, current mission state,
ESP32 status, applied PWM, marker state, PTZ state, and the current START
precheck blocker.

The live preview is refreshed at about 10 frames per second. Its third panel
shows the path centerline and a yellow crosshair over the selected lookahead
target; the marker is generated from the same frame and path estimate used by
the navigator. The page puts the current or most recent stop reason above the
diagnostic details. The Pi launcher persists the latest stop summary in
`~/.config/pbl6-web/last_stop.json` so the cause remains visible after the
mission process restarts.

Run `scripts/run_vehicle_web_pi.sh` on the Pi. Open `http://tomato:8081` from a
device on the same LAN. The launcher stores a random control token with mode
`0600` in `~/.config/pbl6-web/command.token`, and keeps it stable across mission
restarts. The token is also printed in each mission log; enter the current one
in the page before sending commands.

The web endpoint only queues mission commands. START requires an integer Z
scan height from 0 to 150 mm and passes through `MissionManager` precheck.
Pause, stop, emergency stop, and PTZ reset use the existing mission and
interlock paths. The endpoint does not write GPIO or send motor PWM.
