import unittest
from pbl6_edge.control.encoder_gate import FieldTrialEncoderGate


class EncoderGateTests(unittest.TestCase):
    def sample(self, time, counts=(4303,3817), valid=(True,True)):
        return time, dict(zip(('left_count','right_count','left_valid','right_valid'), (*counts,*valid)))

    def test_actual_first_pulse_invalid_speed_then_valid(self):
        gate=FieldTrialEncoderGate()
        self.assertIsNone(gate.check(self.sample(1),1,False))
        self.assertIsNone(gate.check(self.sample(1.01),1.02,True))
        self.assertIsNone(gate.check(self.sample(1.32,(4304,3819),(False,True)),1.35,True))
        self.assertEqual(gate.state,'STARTUP_WAITING_FOR_SPEED')
        self.assertIsNone(gate.check(self.sample(1.49,(4305,3820)),1.50,True))
        self.assertTrue(gate.complete)
        self.assertEqual(gate.check(self.sample(1.60,(4306,3821),(False,True)),1.61,True),'field_trial_encoder_invalid')

    def test_missing_pulses_and_stale_or_regressed_counts_stop(self):
        gate=FieldTrialEncoderGate()
        self.assertIsNone(gate.check(self.sample(1),1,True))
        self.assertEqual(gate.check(self.sample(1.51,(4303,3820)),1.52,True),'field_trial_encoder_no_startup_progress')
        gate=FieldTrialEncoderGate()
        self.assertIsNone(gate.check(self.sample(1),1,True))
        self.assertEqual(gate.check(self.sample(1.1,(4302,3818)),1.1,True),'field_trial_encoder_counter_regressed')
        self.assertEqual(gate.check(self.sample(1),1.36,True),'field_trial_encoder_stale')
        self.assertEqual(gate.check(self.sample(2),1.99,True),'field_trial_encoder_stale')

    def test_speed_unready_cannot_extend_startup_forever(self):
        gate=FieldTrialEncoderGate()
        self.assertIsNone(gate.check(self.sample(1),1,True))
        self.assertIsNone(gate.check(self.sample(1.4,(4304,3818),(False,False)),1.4,True))
        self.assertIsNone(gate.check(self.sample(1.7,(4305,3819),(False,False)),1.7,True))
        self.assertEqual(gate.check(self.sample(1.81,(4306,3820),(False,False)),1.81,True),'field_trial_encoder_speed_unready')
