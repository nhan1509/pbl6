"""Extract forward steady-state PWM/speed points from manual-drive JSONL logs."""
import argparse
from collections import defaultdict
import json
from math import pi
from pathlib import Path
from statistics import median

METERS_PER_PULSE = pi * .065 / 20


def analyze(path, min_pwm=180):
    groups, group = [], []
    invalid_lines = 0
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            invalid_lines += 1
            continue
        if row.get('event') != 'drive_sample':
            continue
        pwm, encoder = row.get('applied_pwm'), row.get('encoder', {})
        ages = (row.get('telemetry_age_s'), row.get('encoder_age_s'))
        valid = (row.get('calibration_phase') != 'startup' and pwm and len(pwm) == 2 and pwm[0] == pwm[1] and min_pwm <= pwm[0] <= 255
                 and pwm == row.get('target_pwm') and row.get('direction') == 'forward'
                 and all(age is not None and 0 <= age <= .25 for age in ages)
                 and encoder.get('left_valid') and encoder.get('right_valid'))
        if not valid or (group and (pwm != group[-1]['applied_pwm'] or row['monotonic_s']-group[-1]['monotonic_s'] > .35)):
            if group:
                groups.append(group)
            group = []
        if valid:
            group.append(row)
    if group:
        groups.append(group)
    result = []
    for group in groups:
        steady = [row for row in group if row['monotonic_s']-group[0]['monotonic_s'] >= .4]
        if len(steady) < 2:
            continue
        a, b = steady[0], steady[-1]
        duration = (b['monotonic_s']-b['encoder_age_s'])-(a['monotonic_s']-a['encoder_age_s'])
        if duration < 1:
            continue
        delta = [b['encoder'][key]-a['encoder'][key] for key in ('left_count','right_count')]
        if min(delta) < 5:
            continue
        result.append({'pwm': a['applied_pwm'][0], 'duration_s': duration, 'encoder_delta': delta,
                       'speed_mps': [n*METERS_PER_PULSE/duration for n in delta],
                       'source': str(path), 'start_monotonic_s': a['monotonic_s']})
    return result, invalid_lines


def summarize(paths, load_condition, min_pwm=180):
    episodes, invalid_lines = [], 0
    for path in paths:
        rows, invalid = analyze(path,min_pwm)
        episodes.extend(rows)
        invalid_lines += invalid
    bins = defaultdict(list)
    for row in episodes:
        bins[row['pwm']].append(row['speed_mps'])
    curves = [[], []]
    measurements = []
    for pwm, values in sorted(bins.items()):
        medians = [median(value[wheel] for value in values) for wheel in range(2)]
        measurements.append({'pwm':pwm,'repeat_count':len(values),'median_mps':medians,
                             'min_mps':[min(v[i] for v in values) for i in range(2)],
                             'max_mps':[max(v[i] for v in values) for i in range(2)],
                             'relative_mad':[median(abs(v[i]-medians[i]) for v in values)/medians[i]
                                             for i in range(2)]})
        if len(values) < 2:
            continue
        for wheel in range(2):
            curves[wheel].append([pwm, medians[wheel]])
    enough = all(len(curve) >= 3 and all(a[1] < b[1] for a,b in zip(curve,curve[1:])) for curve in curves)
    return {'version': 1, 'measured': enough, 'load_condition': load_condition,
            'meters_per_pulse': METERS_PER_PULSE, 'left': curves[0], 'right': curves[1],
            'measurements':measurements,
            'episodes': episodes, 'invalid_json_lines': invalid_lines,
            'status': 'MEASURED_PREVIEW_ONLY' if enough else 'INSUFFICIENT_STEADY_STATE_DATA'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', type=Path)
    parser.add_argument('--load-condition', choices=('lifted','loaded','unknown'), required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--min-pwm', type=int, default=180, help='Include measured lower-duty points for experimental control')
    args = parser.parse_args()
    if not 1 <= args.min_pwm <= 255:
        parser.error('min-pwm must be in 1..255')
    summary = summarize(args.logs, args.load_condition, args.min_pwm)
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(summary, out, indent=2)
    print(json.dumps({k:v for k,v in summary.items() if k != 'episodes'}, indent=2))
    return 0 if summary['measured'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
