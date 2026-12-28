import unittest

from pbl6_edge.mission.app_bridge import AppApi, AppJob, app_robot_payload, translate_command


class AppBridgeTests(unittest.TestCase):
    def test_core_mission_command_translation(self):
        cases = (("BAT_DAU_CHUYEN", {"tram": ["S01"]}, "START"),
                 ("TAM_DUNG", {}, "PAUSE"), ("TIEP_TUC", {}, "RESUME"),
                 ("DUNG", {}, "ABORT"))
        for source, payload, expected in cases:
            command, error = translate_command(AppJob("a" * 32, source, payload))
            self.assertEqual((command, error), (expected, None))

    def test_start_route_must_match_manager_sequential_station_ids(self):
        good = AppJob("a" * 32, "BAT_DAU_CHUYEN", {"tram": ["S01", "S02", "S03"]})
        app_default = AppJob("b" * 32, "BAT_DAU_CHUYEN", {"tram": ["tram_01", "tram_02", "tram_03"]})
        bad = AppJob("a" * 32, "BAT_DAU_CHUYEN", {"tram": ["S01", "S03"]})
        self.assertEqual(translate_command(good), ("START", None))
        self.assertEqual(translate_command(app_default), ("START", None))
        self.assertIsNone(translate_command(bad)[0])
        self.assertIn("S01", translate_command(bad)[1])

    def test_pan_z_mission(self):
        for z, expected in [(0, "START"), (150, "START"), (151, None)]:
            job = AppJob("a"*32, "BAT_DAU_CHUYEN", {"tram": ["S01"], "z": z})
            self.assertEqual(translate_command(job)[0], expected)
        base = {
            "state": "streaming", "frame_age_ms": 20, "serial_state": "LOCKED",
            "serial_telemetry_age_ms": 100, "encoder_age_ms": 80,
            "encoder_counts": [5, 5], "applied_pwm": [0, 0], "fault": "NONE",
        }
        status = app_robot_payload(base, z_homed=True, pose_ready=True)
        self.assertTrue(status["xe_san_sang"])
        self.assertEqual(status["ptz_axes"], ["pan", "z"])
        self.assertTrue(status["goc_z_da_xac_nhan"])

    def test_unimplemented_ptz_and_route_commands_are_rejected(self):
        for source in ("home", "chup", "quet", "DAT_Z_QUET", "DI_DEN_TRAM", "HUY_VA_VE"):
            command, error = translate_command(AppJob("a" * 32, source, {}))
            self.assertIsNone(command, source)
            self.assertTrue(error, source)

    def test_manual_pose_accepts_both_angle_endpoints(self):
        for pan in (0, 180):
            self.assertEqual(translate_command(AppJob('a'*32, 'tu_the', dict(pan=pan, z=50))),
                             ('SET_PTZ', None))
        self.assertIsNone(translate_command(AppJob('a'*32, 'tu_the', dict(pan=181, tilt=0, z=50)))[0])

    def test_reset_requires_operator_confirmation(self):
        self.assertEqual(translate_command(AppJob('a'*32, 'RESET_PTZ', {'confirmed': True})),
                         ('RESET_PTZ', None))
        self.assertIsNone(translate_command(AppJob('a'*32, 'RESET_PTZ', {}))[0])

    def test_precheck_never_fabricates_encoder_or_z_home(self):
        base = {
            "state": "streaming", "frame_age_ms": 20, "serial_state": "LOCKED",
            "serial_telemetry_age_ms": 100, "encoder_age_ms": 80,
            "encoder_counts": [5, 5], "applied_pwm": [0, 0], "fault": "NONE",
        }
        self.assertFalse(app_robot_payload(base, z_homed=False)["xe_san_sang"])
        ready = app_robot_payload(base, z_homed=True)
        self.assertTrue(ready["xe_san_sang"])
        self.assertTrue(ready["esp32"]["held"])
        self.assertTrue(ready["esp32"]["quiet"])
        missing_encoder = dict(base, encoder_counts=None)
        self.assertFalse(app_robot_payload(missing_encoder, z_homed=True)["xe_san_sang"])
        stale = dict(base, serial_telemetry_age_ms=1000)
        self.assertFalse(app_robot_payload(stale, z_homed=True)["xe_san_sang"])

    def test_no_unreported_sensor_fields_are_added(self):
        payload = app_robot_payload({"state": "streaming", "frame_age_ms": 50,
                                     "serial_state": "FAULT", "applied_pwm": [0, 0],
                                     "fault": "RIGHT_STALL"})
        self.assertNotIn("sonar", payload)
        self.assertNotIn("line_sensor", payload)
        self.assertFalse(payload["xe_san_sang"])
        self.assertEqual(payload["esp32"]["fault"], "RIGHT_STALL")

    def test_station_photo_maps_to_existing_app_image_contract(self):
        api = AppApi({"backend_url": "http://example.test", "api_key": "unused",
                      "vehicle_id": "unused"})
        sent = {}
        api.post = lambda path, body: sent.update(path=path, body=body)
        api.station_image("a" * 32, b"png-bytes", {
            "captured_at_unix": 123.0, "station": "S01", "preset": "FRONT",
            "pan_estimated": 90, "tilt_estimated": 90, "z_estimated_mm": 0,
        }, [{"nhan": "healthy", "tin_cay": .9, "xyxy": [1, 2, 30, 40]}], 12.0,
           mission_id="b" * 32)
        image = sent["body"]["ket_qua"]["anh"][0]
        self.assertEqual(sent["path"], "/api/ket_qua")
        self.assertEqual(sent["body"]["ma_chuyen"], "b" * 32)
        self.assertEqual(image["anh_id"], "a" * 32)
        self.assertEqual(image["doi_tuong"][0]["nhan"], "healthy")
        self.assertEqual(image["tram"], "S01")


if __name__ == "__main__":
    unittest.main()
