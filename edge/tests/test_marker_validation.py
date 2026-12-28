from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from pbl6_edge.camera.usb_profile import load_usb_profile
from pbl6_edge.vision.marker_validation import Bar, Observation, MarkerSequence, LiveMarkerMonitor, load_marker_config
from pbl6_edge.vision.marker_validation import _PendingBar, observe_bars


class MarkerValidationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_marker_config(Path(__file__).resolve().parents[1]/"config/marker_validation.json")

    def test_complete_clusters_and_deduplication(self):
        # Model bar observations, not synthetic images or hardware evidence.
        for count,kind in ((1,"START"),(2,"STATION"),(3,"END")):
            sequence=MarkerSequence(self.cfg)
            events=[]
            positions=[.3+i*.065 for i in range(count)]
            for frame_id in range(90):
                distance=frame_id*.009
                nearest=distance+.15-.05636
                farthest=distance+.15+.05636
                visible=[p for p in positions if nearest-.015 <= p <= farthest+.015]
                bars=tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03)
                           for p in visible if nearest+.015 < p < farthest-.015)
                event=sequence.update(frame_id,distance,Observation(bars,not visible),240,.0004717)
                if event:
                    events.append(event)
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]["kind"],kind)
            self.assertEqual(events[0]["count"],count)

    def test_jieli_marker_positions_use_measured_axle_and_perspective(self):
        cfg = dict(self.cfg, camera_forward_m=.165, perspective_per_px=-.000418)
        sequence = MarkerSequence(cfg)
        sequence.update(1, 0., Observation((), True), 320, .00060898)
        sequence.update(2, 0., Observation((Bar(60,120,.08,.03),),False), 320, .00060898)
        self.assertAlmostEqual(sequence.pending[0].position, .165 + .060898 / .9582)

    def test_jieli_start_with_reflection_and_trailing_bar(self):
        profile = load_usb_profile(Path(__file__).resolve().parents[1]/'config/usb_webcam_jieli.json')
        cfg = dict(self.cfg, marker_close_width_px=profile['marker_close_width_px'])
        sx, sy = profile['meters_per_pixel_x'], profile['meters_per_pixel_y']
        frame = np.full((320,240,3), 225, np.uint8)
        frame[:178,110:160] = 40
        frame[178:229,64:202] = 40
        frame[205:229,136:150] = 200
        bars = observe_bars(frame, sx, sy, cfg).bars
        self.assertEqual(len(bars), 1)
        self.assertTrue(bars[0].leading_clear)
        frame[275:317,64:202] = 40
        self.assertFalse(observe_bars(frame, sx, sy, cfg).bars[0].leading_clear)

    def test_bar_cut_by_image_side_is_accepted_only_with_matching_line(self):
        # Field stop 2026-12-27 22:09: END bars ran past the right image side.
        profile = load_usb_profile(Path(__file__).resolve().parents[1]/'config/usb_webcam_jieli.json')
        cfg = dict(self.cfg, marker_close_width_px=profile['marker_close_width_px'])
        sx, sy = profile['meters_per_pixel_x'], profile['meters_per_pixel_y']
        def frame(line,bar):
            image = np.full((320,240,3), 225, np.uint8)
            image[:,line:line+50] = 40
            image[140:189,bar[0]:bar[1]] = 40
            return image
        right = observe_bars(frame(161,(119,240)),sx,sy,cfg)
        self.assertEqual(len(right.bars),1)
        self.assertAlmostEqual(right.bars[0].center_x,185.5,delta=1)
        self.assertFalse(right.clear_line)
        self.assertEqual(len(observe_bars(frame(29,(0,121)),sx,sy,cfg).bars),1)
        # Dark area joined to the line on one side only, such as a photo.
        self.assertEqual(observe_bars(frame(161,(161,240)),sx,sy,cfg).bars,())
        # The missing end should have been visible.
        self.assertEqual(observe_bars(frame(95,(53,240)),sx,sy,cfg).bars,())

    def test_delayed_encoder_does_not_split_one_bar(self):
        # Field run 2026-12-27 22:50: START was seen again 22.3 mm further on departure.
        sequence = MarkerSequence(self.cfg)
        sequence.ready = True
        sequence.pending = [_PendingBar(.10434,377,1)]
        row = 119.5-(.12665-.15)/.0004717
        sequence.update(2,0.,Observation((Bar(row,120,.08,.03),),False),240,.0004717)
        self.assertEqual(len(sequence.pending),1)

    def test_shadow_at_image_bottom_does_not_block_clear_line(self):
        # Field runs 2026-12-28 11:12 to 11:20: S02 was seen but never confirmed.
        def frame(rows):
            image = np.full((320,240,3), 225, np.uint8)
            image[:,95:145] = 40
            for a,b in rows:
                image[a:b,55:185] = 40
            return image
        observe = lambda rows: observe_bars(frame(rows),.0006,.0006,dict(self.cfg,marker_close_width_px=17))
        self.assertTrue(observe([(306,320)]).clear_line)
        self.assertTrue(observe([(200,205)]).clear_line)
        self.assertFalse(observe([(0,8)]).clear_line)
        self.assertFalse(observe([(150,200)]).clear_line)

    def test_end_cluster_needs_three_regular_bars(self):
        for positions,expected in (((.2,.265,.33),True),((.2,.265),False),((.2,.265,.39),False)):
            sequence = MarkerSequence(self.cfg)
            sequence.pending = [_PendingBar(p,2,1) for p in positions]
            self.assertEqual(sequence.end_cluster(),expected)

    def test_jieli_start_near_image_bottom_with_shadow_beside_track(self):
        # Field pose 2026-12-27 19:36: only 21 mm of floor is visible behind START.
        profile = load_usb_profile(Path(__file__).resolve().parents[1]/'config/usb_webcam_jieli.json')
        cfg = dict(self.cfg, marker_close_width_px=profile['marker_close_width_px'])
        sx, sy = profile['meters_per_pixel_x'], profile['meters_per_pixel_y']
        frame = np.full((320,240,3), 205, np.uint8)
        frame[:230,114:163] = 45
        frame[230:282,70:210] = 45
        frame[296:,:12] = 45
        bar, = observe_bars(frame, sx, sy, cfg).bars
        self.assertTrue(bar.leading_clear)
        # The line fills the gap between two station bars: never a START.
        frame[282:,114:163] = 45
        bar, = observe_bars(frame, sx, sy, cfg).bars
        self.assertFalse(bar.leading_clear)
        # Too little floor behind the bar is not evidence.
        near = np.full((320,240,3), 205, np.uint8)
        near[:256,114:163] = 45
        near[256:308,70:210] = 45
        self.assertFalse(observe_bars(near, sx, sy, cfg).bars[0].leading_clear)

    def test_jieli_route_replay_from_pixels(self):
        profile = load_usb_profile(Path(__file__).resolve().parents[1]/'config/usb_webcam_jieli.json')
        k = profile['perspective_per_px']
        cfg = dict(self.cfg, camera_forward_m=profile['forward_mount_mm']/1000, perspective_per_px=k,
                   marker_close_width_px=profile['marker_close_width_px'])
        sx, sy = profile['meters_per_pixel_x'], profile['meters_per_pixel_y']
        width, height = profile['resolution']
        y, x = np.indices((height, width))
        dy = height/2 - y
        forward = cfg['camera_forward_m'] + sy*dy/(1+k*dy)
        lateral = sx*(x-width/2)/(1+k*dy)
        centers = [.325, .760, .825, 1.270, 1.335, 1.820, 1.885, 1.950]
        sequence = MarkerSequence(cfg)
        seen = []
        for frame_id in range(238):
            distance = frame_id*.009
            black = abs(lateral) < .015
            for center in centers:
                if forward.min()-.015 <= center-distance <= forward.max()+.015:
                    black |= (abs(forward+distance-center)<.015) & (abs(lateral)<.040)
            frame = np.full((height,width,3), 230, np.uint8)
            frame[black] = 10
            observation = observe_bars(frame, sx, sy, cfg)
            event = sequence.update(frame_id, distance, observation, height, sy)
            if event:
                seen.append(event['kind'])
        self.assertEqual(seen, ['START','STATION','STATION','END'])

    def test_initial_verified_bar_and_terminal_blank(self):
        for count,kind in ((1,"START"),(2,"STATION"),(3,"END")):
            sequence=MarkerSequence(self.cfg)
            positions=[.18+i*.065 for i in range(count)]
            events=[]
            for frame_id in range(70):
                distance=frame_id*.009
                near=distance+.15-.05636
                far=distance+.15+.05636
                visible=[p for p in positions if near-.015 <= p <= far+.015]
                bars=tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03,
                               leading_clear=(p==positions[0] and frame_id==0)) for p in visible
                           if near+.015 < p < far-.015)
                event=sequence.update(frame_id,distance,Observation(bars,not visible and count<3,
                                                                     not visible and count==3),240,.0004717)
                if event:
                    events.append(event)
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]["kind"],kind)

    def test_unconfirmed_and_recording_gap_not_counted(self):
        sequence=MarkerSequence(self.cfg)
        sequence.update(0,0,Observation((),True),240,.0004717)
        sequence.update(1,.01,Observation((Bar(120,160,.08,.03),),False),240,.0004717)
        sequence.update(2,.2,Observation((),False),240,.0004717)
        self.assertEqual(sequence.rejected,1)
        self.assertIsNone(sequence.update(3,.21,Observation((Bar(120,160,.08,.03),),False),240,.0004717))
        self.assertFalse(sequence.pending)

    def test_live_monitor_recognizes_only_active_straight_segment(self):
        monitor=LiveMarkerMonitor(self.cfg,.0004725,.0004717,.01)
        image=np.zeros((240,320,3),dtype=np.uint8)
        with patch('pbl6_edge.vision.marker_validation.observe_bars') as observe:
            observe.return_value=Observation((Bar(100,160,.08,.03,True),),False)
            status=monitor.update(0,image,(0.,{'left_count':0,'right_count':0}),0.,0,False,True)
            self.assertTrue(status['ready'])
            self.assertFalse(monitor.sequence.pending)
            status=monitor.update(1,image,(.1,{'left_count':0,'right_count':0}),.1,0,True,False)
            self.assertFalse(status['ready'])
            for i in range(2,5):
                status=monitor.update(i,image,(i/10,{'left_count':0,'right_count':0}),i/10,0,True,True)
            observe.return_value=Observation((),True)
            for i in range(5,30):
                status=monitor.update(i,image,(i/10,{'left_count':2*(i-4),'right_count':2*(i-4)}),i/10,0,True,True)
                if status['event']:
                    break
            self.assertEqual(status['event']['kind'],'START')
            self.assertEqual(status['event']['count'],1)
            self.assertIsNone(monitor.update(31,image,(3.1,{'left_count':50,'right_count':50}),3.1,0,False,True)['event'])

    def test_live_start_continues_and_station_latches(self):
        monitor=LiveMarkerMonitor(self.cfg,.0004725,.0004717,.01)
        image=np.zeros((240,320,3),dtype=np.uint8)
        positions=(.30,.60,.665)
        observed=[]
        with patch('pbl6_edge.vision.marker_validation.observe_bars') as observe:
            for i in range(100):
                distance=i*.01
                near=distance+.15-.05636
                far=distance+.15+.05636
                visible=[p for p in positions if near-.015 <= p <= far+.015]
                bars=tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03)
                           for p in visible if near+.015 < p < far-.015)
                observe.return_value=Observation(bars,not visible)
                event=monitor.update(i,image,(i/10,{'left_count':i,'right_count':i}),i/10,0,True,True)['event']
                if event and (not observed or event != observed[-1]):
                    observed.append(event)
        self.assertEqual([e['kind'] for e in observed],['START','STATION'])
        self.assertEqual(monitor.event['kind'],'STATION')

    def test_live_end_with_sparse_encoder_samples(self):
        monitor = LiveMarkerMonitor(self.cfg, .0004725, .0004717, .01)
        image = np.zeros((240, 320, 3), dtype=np.uint8)
        positions = (.30, .365, .43)
        event = None
        with patch('pbl6_edge.vision.marker_validation.observe_bars') as observe:
            for i in range(130):
                timestamp = i / 30
                distance = timestamp * .20
                sample_index = i // 6
                counts = sample_index * 4
                near = distance + .15 - .05636
                far = distance + .15 + .05636
                visible = [p for p in positions if near-.015 <= p <= far+.015]
                bars = tuple(Bar(119.5-(p-distance-.15)/.0004717, 159.5, .08, .03)
                             for p in visible if near+.015 < p < far-.015)
                observe.return_value = Observation(bars, not visible)
                sample = (sample_index / 5, {'left_count': counts, 'right_count': counts})
                status = monitor.update(i, image, sample, timestamp, 0, True, True)
                if status['event']:
                    event = status['event']
                    break
        self.assertIsNotNone(event)
        self.assertEqual(event['kind'], 'END')
        self.assertEqual(event['count'], 3)
        self.assertEqual(monitor.sequence.rejected, 0)
        for actual, expected in zip(event['bar_centers_m'], positions):
            self.assertAlmostEqual(actual, expected, places=3)

    def test_wrong_spacing_rejected(self):
        sequence=MarkerSequence(self.cfg)
        positions=[.30,.34]
        events=[]
        for frame_id in range(80):
            distance=frame_id*.009
            nearest=distance+.15-.05636
            farthest=distance+.15+.05636
            visible=[p for p in positions if nearest-.015 <= p <= farthest+.015]
            bars=tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03)
                       for p in visible if nearest+.015 < p < farthest-.015)
            event=sequence.update(frame_id,distance,Observation(bars,not visible),240,.0004717)
            if event:
                events.append(event)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["event"],"marker_rejected")
        self.assertFalse(events[0]['spacing_valid'])

    def test_marker_rejection_distinguishes_support_from_spacing(self):
        sequence = MarkerSequence(self.cfg)
        positions = (.30,.365)
        events = []
        for frame_id in range(80):
            distance = frame_id*.009
            near = distance+.15-.05636
            far = distance+.15+.05636
            visible = [p for p in positions if near-.015 <= p <= far+.015]
            bars = tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03)
                         for p in visible if near+.015 < p < far-.015 and (p == positions[0] or frame_id == 24))
            event = sequence.update(frame_id,distance,Observation(bars,not visible),240,.0004717)
            if event:
                events.append(event)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]['event'],'marker_rejected')
        self.assertFalse(events[0]['support_confirmed'])
        self.assertTrue(events[0]['spacing_valid'])
        self.assertEqual(events[0]['bar_support_frames'][1],1)

    def test_mission_accepts_complete_single_frame_secondary_bar_with_valid_spacing(self):
        for count,kind in ((2,'STATION'),(3,'END')):
            sequence = MarkerSequence(self.cfg,allow_secondary_single_frame=True)
            positions = tuple(.30+i*.065 for i in range(count))
            events = []
            for frame_id in range(90):
                distance = frame_id*.009
                near = distance+.15-.05636
                far = distance+.15+.05636
                visible = [p for p in positions if near-.015 <= p <= far+.015]
                bars = tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03)
                             for p in visible if near+.015 < p < far-.015
                             and (p == positions[0] or frame_id == round((p-.15)/.009)))
                event = sequence.update(frame_id,distance,Observation(bars,not visible),240,.0004717)
                if event:
                    events.append(event)
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]['kind'],kind)
            self.assertEqual(events[0]['classification_quality'],'RELAXED_SECONDARY_SUPPORT')
            self.assertTrue(events[0]['spacing_valid'])
            self.assertFalse(events[0]['support_confirmed'])

    def test_verified_entry_evidence_does_not_count_bar_or_trailing_clear(self):
        sequence = MarkerSequence(self.cfg)
        sequence.update(0,0.,Observation((),False),240,.0004717,entry_evidence=True)
        self.assertTrue(sequence.ready)
        self.assertFalse(sequence.pending)
        self.assertEqual(sequence.clear_frames,0)
        # The first complete bar may lack its own leading clear region near an
        # arc exit. Evidence from the preceding clear stripe establishes readiness.
        sequence.update(1,.01,Observation((Bar(100,160,.08,.03),),False),240,.0004717)
        self.assertEqual(len(sequence.pending),1)
        self.assertEqual(sequence.pending[0].frames,1)
        self.assertEqual(sequence.clear_frames,0)

    def test_station_clearance_survives_next_marker_entering_view(self):
        # Observations of a two-bar station, then clearance, then a separate
        # terminal group entering the image before the station commit gate.
        for first_end, use_leading_clear in ((.50,True),(.525,False)):
            sequence = MarkerSequence(self.cfg, allow_secondary_single_frame=True)
            positions = (.30,.365,first_end,first_end+.065,first_end+.130)
            events = []
            for frame_id in range(130):
                distance = frame_id*.006
                near = distance+.15-.05636
                far = distance+.15+.05636
                visible = [p for p in positions if near-.015 <= p <= far+.015]
                bars = tuple(Bar(119.5-(p-distance-.15)/.0004717,159.5,.08,.03,
                                 leading_clear=(use_leading_clear and p==first_end and near+.015 < p-.065 < far-.015))
                             for p in visible if near+.015 < p < far-.015)
                event = sequence.update(frame_id,distance,Observation(bars,not visible),240,.0004717)
                if event:
                    events.append(event)
            self.assertEqual([e['kind'] for e in events], ['STATION','END'])
            self.assertEqual(sequence.rejected,0)
            self.assertAlmostEqual(events[0]['bar_centers_m'][-1],.365,places=3)


if __name__=="__main__":
    unittest.main()
