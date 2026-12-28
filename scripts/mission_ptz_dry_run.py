"""Exercise real station PTZ and image capture while vehicle motion is locked."""
import argparse
import json
from pathlib import Path
import sys
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'edge/src'))

from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState
from pbl6_edge.ptz.jsonl import PTZChannel
from pbl6_edge.ptz.station_capture import StationCapture, load_station_presets
from pbl6_edge.ptz.station_task import StationPTZTask


class LockedVehicle:
    def permits_motion(self):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial-port', required=True)
    parser.add_argument('--camera-device', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--z', type=int, default=30)
    parser.add_argument('--status-only', action='store_true')
    parser.add_argument('--home-only', action='store_true', help='Test Z HOME then STOP without moving Pan')
    parser.add_argument('--hold-pose', action='store_true', help='Require PTZ minor 2 and test the full held-pose sequence')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)

    def emit(event):
        print(json.dumps(event), flush=True)

    class TracePTZChannel(PTZChannel):
        def submit(self, command_id, sequence, name, payload, now):
            accepted = super().submit(command_id, sequence, name, payload, now)
            if accepted and name != 'PTZ_STATUS':
                emit(dict(event='ptz_command', command=name, command_id=command_id, payload=payload))
            return accepted

        def poll(self):
            reply = super().poll()
            if reply:
                emit(dict(event='ptz_reply', **{k: reply.get(k) for k in (
                    'command_id', 'status', 'error', 'ptz_state', 'armed', 'held', 'z_min', 'z_max',
                    'minor', 'stable', 'pan_estimated', 'z_estimated_mm', 'high')}))
            return reply

    channel = TracePTZChannel()
    capture = StationCapture(args.camera_device, args.output)
    task = StationPTZTask(channel, capture, emit,
                          load_station_presets(ROOT / 'edge/config/phase9_station_ptz.json'),
                          hold_pose=args.hold_pose)
    task.configure_scan(args.z)
    samples = {}
    def receive(event):
        for name in ('telemetry', 'encoder'):
            if name in event:
                samples[name] = (monotonic(), event[name])

    service = SerialService(NativeUsbTransport(args.serial_port), LockedVehicle(),
                            SerialMode.PWM_FIELD, mission_field=True, logger=receive,
                            ptz_channel=channel, ptz_permit=lambda: task.permit)
    previous_counts = None
    stable_since = monotonic()

    def stopped(now):
        nonlocal previous_counts, stable_since
        stamp, telemetry = samples.get('telemetry', (0, {}))
        enc_stamp, encoder = samples.get('encoder', (0, {}))
        counts = tuple(encoder.get(k) for k in ('left_count', 'right_count'))
        if counts != previous_counts:
            previous_counts, stable_since = counts, now
        return (service.state == SerialState.LOCKED and service.pwm_capable
                and 0 <= now-stamp <= .35 and 0 <= now-enc_stamp <= .35
                and telemetry.get('armed') is False and telemetry.get('fault') == 'NONE'
                and telemetry.get('left_pwm') == telemetry.get('right_pwm') == 0
                and all(type(v) is int and v >= 0 for v in counts)
                and now-stable_since >= .5)

    def tick():
        service.step(monotonic())
        now = monotonic()
        stable = stopped(now)
        if task.status == 'RUNNING' and not stable:
            telemetry_at, telemetry = samples.get('telemetry', (0, {}))
            encoder_at, _ = samples.get('encoder', (0, {}))
            emit(dict(event='ptz_vehicle_stop_check_failed', serial_state=service.state.value,
                      pwm=[telemetry.get('left_pwm'), telemetry.get('right_pwm')],
                      armed=telemetry.get('armed'), fault=telemetry.get('fault'),
                      telemetry_age_ms=round((now-telemetry_at)*1000, 2),
                      encoder_age_ms=round((now-encoder_at)*1000, 2),
                      encoder_counts=previous_counts, stable_ms=round((now-stable_since)*1000, 2)))
        task.update(now, service.state == SerialState.LOCKED, stable)
        sleep(.01)

    def complete_task(label):
        deadline = monotonic()+240
        while task.status == 'RUNNING':
            tick()
            if monotonic() > deadline:
                raise RuntimeError(f'{label} PTZ task timeout')
        if task.status != 'COMPLETED':
            raise RuntimeError(f'{label} PTZ task failed')
        task.cancel_task()

    try:
        if args.status_only:
            deadline = monotonic()+4
            while monotonic() < deadline:
                tick()
            emit(dict(event='ptz_status_only', ready_for_drive=task.ready_for_drive,
                      serial_state=service.state.value, last_status=task.last_status))
            return 0
        deadline = monotonic()+15
        def ready():
            now = monotonic()
            if args.home_only:
                return ((task.last_status or {}).get('error') == 'NONE'
                        and task.last_status_at is not None and now-task.last_status_at <= .6
                        and (task.last_status or {}).get('stable') == 1
                        and (task.last_status or {}).get('z_max') == 0 and stopped(now))
            return task.ready_for_drive and stopped(now)

        while not ready():
            if args.home_only and (task.last_status or {}).get('ptz_state') in ('FAULT','ESTOP'):
                raise RuntimeError(f"PTZ is latched: {task.last_status.get('error')}")
            if monotonic() >= deadline or task.status == 'FAILED':
                raise RuntimeError('Vehicle/PTZ precheck failed')
            tick()
        if args.home_only:
            task.start_home_check(monotonic())
            complete_task('Z HOME')
            emit(dict(event='ptz_z_home_check_complete', result='PASS'))
            return 0
        if args.hold_pose:
            task.start_prepare(monotonic())
            complete_task('PREPARE')
        for station in ('S01', 'S02'):
            task.start_task(station, monotonic())
            complete_task(station)
        if args.hold_pose:
            task.start_finish(monotonic())
            complete_task('END')
        emit(dict(event='ptz_dry_run_complete', result='PASS', output=str(args.output)))
        return 0
    except (RuntimeError, KeyboardInterrupt) as error:
        emit(dict(event='ptz_dry_run_failed', reason=str(error)))
        return 1
    finally:
        if args.hold_pose and task.prepared and task.stage == 'IDLE':
            task.prepared = False
            task.request_cancel(monotonic())
        task.cancel_task()
        deadline = monotonic()+3
        while not task.cancel_confirmed and monotonic() < deadline:
            tick()
        emit(dict(event='ptz_dry_run_stop', stop_confirmed=task.cancel_confirmed))
        service.close()
        task.close()


if __name__ == '__main__':
    raise SystemExit(main())
