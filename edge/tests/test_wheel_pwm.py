import unittest
from pbl6_edge.control.wheel_pwm import ForwardPwmMapper


class WheelPwmTests(unittest.TestCase):
    def test_common_scale_keeps_duty_ratio(self):
        mapper = ForwardPwmMapper()
        result = mapper.plan((.06, .078))
        self.assertEqual(result.duty, (180, 234))
        self.assertIsNone(result.reason)
        self.assertEqual(mapper.plan((.078, .06)).duty, (234, 180))

    def test_unreachable_ratio_does_not_clip_individual_wheels(self):
        mapper = ForwardPwmMapper()
        self.assertEqual(mapper.plan((.05,.09)).reason, 'wheel_ratio_unreachable')
        self.assertEqual(mapper.plan((0,.1)).duty, (0,0))
        self.assertEqual(mapper.plan((-.1,.1)).duty, (0,0))

    def test_actual_field_feedback_recovers_nominally_unreachable_ratio(self):
        mapper = ForwardPwmMapper()
        wheels = (.09875002466527,.14124997533473)
        self.assertEqual(mapper.plan(wheels).reason,'wheel_ratio_unreachable')
        result = mapper.plan_observed_ratio(wheels,(180,235),(.114,.172))
        self.assertIsNone(result.reason)
        self.assertEqual(result.duty,(180,223))
        second = mapper.plan_observed_ratio((.080668167,.114503197),(180,245),(.125,.222))
        self.assertIsNone(second.reason)
        self.assertEqual(second.duty,(180,233))
        self.assertIsNotNone(mapper.plan_observed_ratio(wheels,(180,235),(.172,.114)).reason)
        self.assertIsNotNone(mapper.plan_observed_ratio(wheels,(180,235),(0.,.172)).reason)

    def test_measured_curves_preserve_requested_velocity_ratio(self):
        # Synthetic curves exercise inversion; they are never installed as wheel calibration.
        curves = [[(180,.05),(220,.12),(255,.20)],[(180,.06),(220,.15),(255,.23)]]
        mapper = ForwardPwmMapper(curves=curves)
        self.assertEqual(mapper.plan((.12,.15)).duty,(220,220))
        self.assertEqual(mapper.plan((.12,.06)).duty,(220,180))
        with self.assertRaises(ValueError):
            ForwardPwmMapper(curves=[[(180,.1),(220,.09),(255,.2)],curves[1]])

    def test_near_limit_field_feedback(self):
        mapper = ForwardPwmMapper(nominal_pwm=210)
        self.assertEqual(mapper.plan_near_limit_ratio((.0712502859,.1025586605),(180,239),(.193,.24)).duty,(180,251))
        self.assertEqual(mapper.plan_near_limit_ratio((.0876843302,.127015427),(180,228),(.157,.33)).duty,(180,216))
        self.assertEqual(mapper.plan_near_limit_ratio((.127015427,.0876843302),(228,180),(.33,.157)).duty,(216,180))
        self.assertEqual(mapper.plan_near_limit_ratio((.1410650657,.0989349343),(230,190),(.212,.219)).duty,(242,180))
        self.assertEqual(mapper.plan_near_limit_ratio((.0989349343,.1410650657),(190,230),(.219,.212)).duty,(180,242))
        self.assertIsNotNone(mapper.plan_near_limit_ratio((.04,.08),(180,239),(.193,.24)).reason)
        self.assertIsNotNone(mapper.plan_near_limit_ratio((.071,.102),(180,239),(.24,.193)).reason)

    def test_vision_trial_saturates_unreachable_ratios(self):
        mapper = ForwardPwmMapper(nominal_pwm=210)
        self.assertEqual(mapper.plan_vision_trial((.12,.12)).duty,(210,210))
        self.assertEqual(mapper.plan_vision_trial((.14377648122428593,.09622351877571407)).duty,(255,171))
        self.assertEqual(mapper.plan_vision_trial((.09622351877571407,.14377648122428593)).duty,(171,255))
        self.assertEqual(mapper.plan_vision_trial((.05,.12)).duty,(150,255))
        self.assertEqual(mapper.plan_vision_trial((0,.12)).duty,(0,0))
