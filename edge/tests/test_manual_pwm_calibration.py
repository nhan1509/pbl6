import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location('manual_pwm_calibration', Path(__file__).resolve().parents[2] / 'scripts/manual_pwm_calibration.py')
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)


class ManualCalibrationTests(unittest.TestCase):
    def test_stable_episodes_and_reject_taps(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'events.jsonl'
            rows = []
            # Synthetic samples verify the filtering and fitting rules only.
            for p, rate in ((180, 10), (200, 15), (240, 20)):
                for repeat in range(2):
                    start = len(rows) + repeat*10
                    for i in range(30):
                        stamp = start + i/10
                        count = round(i/10*rate)
                        rows.append({'event':'drive_sample','direction':'forward','monotonic_s':stamp,
                                     'applied_pwm':[p,p],'target_pwm':[p,p],
                                     'telemetry_age_s':.05,'encoder_age_s':.05,
                                     'encoder':{'left_count':count,'right_count':count,'left_valid':True,'right_valid':True}})
            path.write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
            report = calibration.summarize([path], 'lifted')
            self.assertTrue(report['measured'])
            self.assertEqual(len(report['episodes']), 6)
            self.assertEqual([p for p,_ in report['left']], [180,200,240])
            path.write_text(json.dumps(rows[0])+'\n')
            self.assertFalse(calibration.summarize([path], 'unknown')['measured'])
