"""Explicit SVG-referenced forward trial. All motion still passes through SerialService."""
from dataclasses import dataclass
from math import atan2, cos, hypot, isfinite, pi, sin
import json
from pathlib import Path
import re
from xml.etree import ElementTree

import numpy as np

from .autonomous import AutonomousDecision
from ..communication.serial_service import SerialState
from ..vision.models import ScanlineState, TrackingState
from .path_geometry.coordinates import CoordinateSpace


@dataclass(frozen=True)
class Segment:
    kind: str
    length_m: float
    direction: int = 0
    radius_m: float = 0.0
    corner_id: int = 0
    marker_intervals_m: tuple = ()

    @property
    def curvature(self):
        return self.direction / self.radius_m if self.kind == 'ARC' else 0.0

    def wheel_distances(self, wheelbase):
        return tuple(self.length_m * (1 + side * self.curvature * wheelbase / 2) for side in (-1, 1))


def load_route(svg):
    """Read the supplied millimetre SVG's vertical straights and horizontal semicircles."""
    root = ElementTree.parse(svg).getroot()
    if root.get('viewBox') != '0 0 1200 1700' or root.get('width') != '1200mm' or root.get('height') != '1700mm':
        raise ValueError('Unexpected route SVG scale')
    paths = [p for p in root if p.tag.rsplit('}', 1)[-1] == 'path' and p.get('stroke-width') == '30']
    if len(paths) != 1 or paths[0].get('transform') or root.get('transform'):
        raise ValueError('Expected one untransformed 30 mm route centerline')
    commands = re.findall(r'([A-Za-z])([^A-Za-z]*)', paths[0].get('d', ''))
    if [name for name, _ in commands] != ['M','V','A','V','A','V']:
        raise ValueError('Unsupported SVG centerline structure')
    x, y = map(float, commands[0][1].split())
    markers = []
    for rect in root:
        if rect.tag.rsplit('}',1)[-1] == 'rect' and rect.get('fill') == 'black':
            rx, ry, w, h = (float(rect.get(k)) for k in ('x','y','width','height'))
            if not all(isfinite(v) for v in (rx,ry,w,h)) or min(w,h) <= 0:
                raise ValueError('Invalid SVG marker geometry')
            markers.append((rx,ry,w,h))
    result, previous_sign, corner = [], None, 0
    for cmd, values in commands[1:]:
        values = tuple(map(float, values.split()))
        if not all(isfinite(v) for v in values):
            raise ValueError('Nonfinite SVG geometry')
        if cmd == 'V':
            end, = values
            sign = 1 if end > y else -1
            if end == y or (previous_sign is not None and sign != previous_sign):
                raise ValueError('SVG straight is inconsistent with arc tangent')
            intervals = []
            for rx,ry,w,h in markers:
                if rx <= x <= rx+w and min(y,end) <= ry <= ry+h <= max(y,end):
                    intervals.append(tuple(sorted(((ry-y)*sign/1000,(ry+h-y)*sign/1000))))
            result.append(Segment('STRAIGHT', abs(end-y)/1000,marker_intervals_m=tuple(sorted(intervals))))
            y, previous_sign = end, sign
        else:
            rx, ry, rotation, large, sweep, end_x, end_y = values
            if (rx != 250 or ry != rx or rotation != 0 or large not in (0,1) or sweep not in (0,1)
                    or end_y != y or abs(end_x-x) != 2*rx
                    or (end_x-x)*previous_sign*(1-2*sweep) <= 0):
                raise ValueError('SVG arc does not match a tangent 250 mm semicircle')
            corner += 1
            result.append(Segment('ARC', pi*rx/1000, 1-2*int(sweep), rx/1000, corner))
            x, previous_sign = end_x, -previous_sign
    return tuple(result)


def load_config(path, selection, *, approach_mm=0):
    cfg = json.loads(Path(path).read_text(encoding='utf-8'))
    if cfg.get('version') != 1 or cfg.get('mode') != 'EXPERIMENTAL_CORNER_MODE':
        raise ValueError('Expected versioned experimental corner profile')
    for key, value in cfg.items():
        if key == 'arc_exit_boost_curvature' and type(value) in (int,float) and value == 0:
            continue
        if key not in ('version','mode','svg') and (type(value) not in (int,float) or not isfinite(value) or value <= 0):
            raise ValueError(f'Invalid experimental parameter {key}')
    if not (cfg['wheelbase_m'] == .13 and cfg['wheel_diameter_m'] == .065 and cfg['pulses_per_turn'] == 20
            and .13 <= cfg['right_arc_effective_wheelbase_m'] <= .16
            and cfg['camera_offset_m'] == .15 and cfg['cruise_mps'] <= .15
            and type(cfg['startup_kick_pwm']) is int and 0 < cfg['startup_kick_pwm'] <= 255
            and cfg['startup_kick_s'] <= .4 and cfg['startup_settle_s'] <= .2
            and cfg['encoder_max_age_s'] <= .5 and cfg['startup_progress_s'] <= 1
            and cfg['stall_s'] <= 2.5 and cfg['vision_confidence'] <= 1
            and cfg['reacquire_mps'] <= cfg['cruise_mps'] and cfg['reacquire_distance_m'] <= .15
            and type(cfg['reacquire_good_frames']) is int and 2 <= cfg['reacquire_good_frames'] <= 10
            and cfg['marker_camera_half_depth_m'] <= .08 and cfg['marker_window_margin_m'] <= .08
            and cfg['arc_max_center_overrun_m'] <= .15):
        raise ValueError('Experimental parameter exceeds verified geometry or trial bounds')
    if not (cfg['arc_entry_boost_curvature'] <= cfg['arc_max_boost_curvature'] <= 3.0
            and cfg['arc_entry_boost_distance_m'] <= .25 and cfg['arc_yaw_feedback_gain'] <= 5.0
            and 0 <= cfg['arc_exit_boost_curvature'] <= 1.0
            and 0 < cfg['arc_exit_boost_start_fraction'] < cfg['arc_exit_boost_full_fraction'] <= 1
            and cfg['arc_outer_pwm_boost'] <= 10 and cfg['arc_inner_pwm_trim'] <= 6
            and cfg['arc_yaw_pwm_gain'] <= 24 and cfg['arc_yaw_pwm_max'] <= 12
            and cfg['approach_heading_pwm_gain'] <= 3 and cfg['approach_heading_pwm_max'] <= 10
            and cfg['right_arc_entry_inner_trim'] <= 16
            and cfg['right_arc_inner_overspeed_gain'] <= 450
            and cfg['right_arc_inner_overspeed_max'] <= 36
            and cfg['right_arc_yaw_trim_gain'] <= 48
            and cfg['right_arc_yaw_trim_max'] <= 20
            and cfg['right_arc_outer_yaw_gain'] <= 67
            and cfg['right_arc_outer_yaw_max'] <= 20
            and .50 <= cfg['right_arc_exit_slow_start'] < 1
            and .4 <= cfg['right_arc_late_yaw_start'] <= .6
            and cfg['right_arc_late_yaw_gain'] <= 60
            and cfg['right_arc_late_yaw_max'] <= 12
            and .4 <= cfg['right_arc_vision_start'] <= .6
            and cfg['right_arc_vision_max_curvature'] <= 6
            and type(cfg['right_arc_vision_confirm_frames']) is int
            and 2 <= cfg['right_arc_vision_confirm_frames'] <= 5
            and 6 <= cfg['right_arc_edge_max_curvature'] <= 8
            and cfg['right_arc_edge_pwm_max'] <= 16
            and .08 <= cfg['right_arc_exit_mps'] <= cfg['cruise_mps']
            and 0 < cfg['right_arc_exit_advance_tolerance_m'] < cfg['right_arc_exit_advance_max_m'] <= .10
            and .10 <= cfg['exit_advance_alignment_lookahead_m'] <= .20
            and cfg['exit_advance_alignment_max_curvature'] <= 2.5
            and cfg['exit_advance_alignment_pwm_max'] <= 28):
        raise ValueError('Experimental arc steering boost exceeds trial bounds')
    route = load_route(Path(path).parent / cfg['svg'])
    arcs = [i for i, segment in enumerate(route) if segment.kind == 'ARC']
    selected = {'corner1':route[arcs[0]:arcs[0]+1], 'corner2':route[arcs[1]:arcs[1]+1],
                'both':route[arcs[0]:arcs[1]+1]}
    first_arc = arcs[1] if selection == 'corner2' else arcs[0]
    if type(approach_mm) is not int or not 0 <= approach_mm <= round(route[first_arc-1].length_m*1000):
        raise ValueError('Approach distance must fit the SVG straight before the selected arc')
    segments = selected[selection]
    if approach_mm:
        segments = (Segment('APPROACH',approach_mm/1000),)+segments
    return cfg, segments


def load_wheel_map(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if data.get('version') != 1 or data.get('measured') is not True or data.get('load_condition') != 'loaded':
        raise ValueError('Experimental FIELD requires measured loaded wheel curves')
    curves = tuple(tuple(tuple(pair) for pair in data[key]) for key in ('left','right'))
    for points in curves:
        if (len(points) < 3 or any(type(p) is not int or not 0 < p <= 255 or not isfinite(v) or v <= 0 for p,v in points)
                or any(a[0] >= b[0] or a[1] >= b[1] for a,b in zip(points, points[1:]))):
            raise ValueError('Wheel map requires three increasing measured points per wheel')
    return curves


def feedforward(points, speed):
    if speed <= 0:
        return 0.0
    previous = (0, 0.0)
    for pwm, velocity in points:
        if speed <= velocity:
            p, v = previous
            return p + (pwm-p)*(speed-v)/(velocity-v)
        previous = pwm, velocity
    return float(points[-1][0])


class ExperimentalCornerController:
    def __init__(self, cfg, segments, curves=None, *, dry_run=False):
        self.cfg, self.segments, self.curves, self.dry_run = cfg, segments, curves, dry_run
        self.mpp = pi * cfg['wheel_diameter_m'] / cfg['pulses_per_turn']
        self.index = 0
        self.baseline = self.last_counts = self.last_sample_at = None
        self.actual = (0.0, 0.0)
        self.odometry_pose = (0.,0.,0.)
        self.last_progress = None
        self.started = None
        self.integral = [0.0, 0.0]
        self.correction = [0.0, 0.0]
        self.wheel_started_at = [None, None]
        self.startup_phase = ['IDLE','IDLE']
        self.started_motion = False
        self.prepared = False
        self.reacquiring = False
        self.reacquire_good_frames = 0
        self.reacquire_start_m = 0.0
        self.marker_window_active = False
        self.arc_entry_window_active = False
        self.completed_segments = []
        self.entry_yaw_pulses = 0
        self.exit_advance_m = 0.
        self.late_vision_frames = 0
        self.late_vision_frame_id = None
        self.late_vision_source = None
        self.late_vision_rejection = None
        self.finished = False
        self.status = {'robot_mode':'EXPERIMENTAL_CORNER_MODE','arc_fallback_state':'WAIT_ARM',
                       'corner_id':segments[0].corner_id,'corner_progress':0.,
                       'soft_fault_reason':None,'hardware_fault_reason':None}

    def stop(self, reason, *, hardware=False, soft=None):
        self.finished = True
        self.status.update(robot_mode='EXPERIMENTAL_CORNER_MODE', arc_fallback_state='STOPPED',
                           soft_fault_reason=soft, hardware_fault_reason=reason if hardware else None,
                           stop_module='experimental_corner', stop_reason=reason, target_velocity=[0.,0.])
        return AutonomousDecision('STOPPED', stop_reason=reason)

    def vision_quality(self, vision, path, now, marker):
        motion = path.command
        if vision.tracking_state != TrackingState.TRACKING:
            return vision.reason or vision.tracking_state.value
        if marker:
            return 'marker_suspected'
        if not 0 <= now-motion.timestamp <= .18:
            return 'stale_vision'
        if not motion.valid or path.lookahead is None:
            return motion.stop_reason or 'lookahead_unavailable'
        confidence = path.geometry.geometry_confidence
        if confidence is None or not self.cfg['vision_confidence'] <= confidence <= 1:
            return 'low_confidence'
        debug = path.lookahead_debug
        normal = {p.row for p in path.geometry.centerline_points if not p.partial}
        if (debug is None or debug.target_confidence is None or debug.target_confidence < self.cfg['vision_confidence']
                or len(set(debug.target_support_rows)) != 2 or not set(debug.target_support_rows) <= normal):
            return 'pwm_mapping_insufficient_support'
        if motion.target_curvature is None or not isfinite(motion.target_curvature):
            return 'curvature_invalid'
        return None


    @staticmethod
    def black_line_rows(vision, frame, expected_width):
        # Verify stripe width perpendicular to its direction and neutral dark pixels.
        if frame is None or not expected_width or frame.ndim != 3 or frame.shape[2] != 3:
            return set()
        height,width = frame.shape[:2]
        rows = sorted((row for row in vision.scanline_results if row.state == ScanlineState.NORMAL_LINE
                       and row.left_edge is not None and row.right_edge is not None and row.center_x is not None
                       and row.quality >= .45 and 0 <= row.y < height
                       and 0 <= row.left_edge < row.right_edge < width),key=lambda row: row.y)
        if len(rows) < 2:
            return set()
        verified = set()
        for i,row in enumerate(rows):
            neighbor = rows[i-1] if i else rows[1]
            dy = row.y-neighbor.y
            if not dy or abs(dy) > 50:
                continue
            stripe_width = (row.right_edge-row.left_edge+1)/hypot(1.,(row.center_x-neighbor.center_x)/dy)
            if not .55*expected_width <= stripe_width <= 1.45*expected_width:
                continue
            samples = frame[row.y,row.left_edge:row.right_edge+1,:].astype(np.int16)
            high,low = samples.max(axis=1),samples.min(axis=1)
            if float(np.mean((high <= 145)&((high-low) <= 50))) >= .60:
                verified.add(row.y)
        return verified

    def late_vision_curvature(self, vision, path, now, marker, frame, expected_width):
        if frame is None or not expected_width:
            return None,'frame_evidence_missing'
        if marker or vision.tracking_state not in (TrackingState.TRACKING,TrackingState.DEGRADED):
            return None,'marker_or_vision_unavailable'
        motion,point,debug = path.command,path.lookahead,path.lookahead_debug
        if (not motion.valid or point is None or debug is None or vision.reason == 'stale_frame'
                or not 0 <= now-motion.timestamp <= .18 or motion.frame_id != vision.frame_id
                or point.coordinate_space != CoordinateSpace.GROUND_SPACE
                or path.geometry.geometry_confidence < self.cfg['vision_confidence']
                or debug.target_confidence is None or debug.target_confidence < self.cfg['vision_confidence']):
            return None,'invalid_or_low_confidence_target'
        support = set(debug.target_support_rows)
        normal = {p.row for p in path.geometry.centerline_points if not p.partial}
        verified = self.black_line_rows(vision,frame,expected_width)
        if len(verified) < 3 or len(support) != 2 or not support <= verified or not support <= normal:
            return None,'black_line_support_missing'
        if not all(isfinite(v) for v in (point.right,point.forward,point.distance)) or point.forward <= 0 or point.distance <= 0:
            return None,'invalid_target_geometry'
        curvature = -2*point.right/(point.distance**2)
        heading = path.geometry.heading_error_rad
        if heading is not None and isfinite(heading):
            curvature += sin(heading)/point.distance
        if not isfinite(curvature):
            return None,'invalid_curvature'
        limit = self.cfg['right_arc_vision_max_curvature']
        return max(-limit,min(limit,curvature)),None

    def right_edge_curvature(self, vision, path, now, marker, frame, expected_width):
        # Use a real complete stripe on two neighboring lower rows and its
        # clipped continuation at the right image edge. Never invent a center.
        if (frame is None or not expected_width or marker
                or vision.tracking_state not in (TrackingState.TRACKING,TrackingState.DEGRADED)
                or vision.reason == 'stale_frame' or path.command.frame_id != vision.frame_id
                or not 0 <= now-path.command.timestamp <= .18
                or path.geometry.coordinate_space != CoordinateSpace.GROUND_SPACE):
            return None
        height,width = frame.shape[:2]
        verified = self.black_line_rows(vision,frame,expected_width)
        normal = sorted((p for p in path.geometry.centerline_points if not p.partial and p.row in verified
                         and p.row >= height*.5 and p.image_x >= width*.65
                         and isfinite(p.right) and isfinite(p.forward)
                         and p.right > 0 and p.forward > 0),key=lambda p:p.row,reverse=True)
        if len(normal) < 2:
            return None
        near,next_point = normal[:2]
        if not 0 < near.row-next_point.row <= 50 or next_point.image_x <= near.image_x:
            return None
        partial = [r for r in vision.scanline_results if r.state == ScanlineState.PARTIAL_LINE
                   and r.left_edge is not None and r.right_edge is None and r.quality >= .55
                   and 0 <= r.y < next_point.row and next_point.row-r.y <= 96
                   and next_point.image_x <= r.left_edge+expected_width/2
                   and 0 <= r.left_edge < width and width-r.left_edge >= .20*expected_width]
        for row in partial:
            pixels = frame[row.y,row.left_edge:width,:].astype(np.int16)
            high,low = pixels.max(axis=1),pixels.min(axis=1)
            if float(np.mean((high <= 145)&((high-low) <= 50))) >= .60:
                radius = hypot(near.right,near.forward)
                curvature = -2*near.right/(radius**2)
                return max(-self.cfg['right_arc_edge_max_curvature'],min(-4.,curvature))
        return None

    def effective_wheelbase(self, segment):
        # Operator observed about 150 deg of actual heading change for 180 deg
        # reported by nominal odometry during loaded right turns.
        if not self.dry_run and ((segment.kind == 'ARC' and segment.direction == -1)
                                 or segment.kind == 'EXIT_ADVANCE'):
            return self.cfg['right_arc_effective_wheelbase_m']
        return self.cfg['wheelbase_m']

    def sample(self, encoder_sample, telemetry_sample, now):
        if encoder_sample is None or not 0 <= now-encoder_sample[0] <= self.cfg['encoder_max_age_s']:
            return 'encoder_telemetry_missing', None
        stamp, data = encoder_sample
        counts = tuple(data.get(k) for k in ('left_count','right_count'))
        if any(type(v) is not int or v < 0 for v in counts):
            return 'encoder_counter_invalid', None
        if self.last_counts is not None and any(a < b for a,b in zip(counts,self.last_counts)):
            return 'encoder_counter_regression', None
        if telemetry_sample is None or not 0 <= now-telemetry_sample[0] <= self.cfg['encoder_max_age_s']:
            return 'motor_telemetry_missing', None
        telemetry = telemetry_sample[1]
        if telemetry.get('fault') != 'NONE':
            return str(telemetry.get('fault') or 'motor_fault'), None
        dt = 0.0 if self.last_sample_at is None else stamp-self.last_sample_at
        if dt > 0:
            wheel_distances = tuple((a-b)*self.mpp for a,b in zip(counts,self.last_counts))
            count_speeds = tuple(distance/dt for distance in wheel_distances)
            if self.started is not None:
                left,right = wheel_distances
                self.odometry_pose = self.advance_pose(self.odometry_pose,(left+right)/2,
                                                       (right-left)/self.effective_wheelbase(self.segments[self.index]))
            measured = tuple(telemetry.get(k) for k in ('left_measured_abs_mps','right_measured_abs_mps'))
            valid = tuple(data.get(k) is True for k in ('left_valid','right_valid'))
            synchronized = abs(telemetry_sample[0]-stamp) <= .08
            self.actual = tuple(v if synchronized and ok and isinstance(v,(float,int)) and isfinite(v) and 0 <= v <= 2
                                else c for v,c,ok in zip(measured,count_speeds,valid))
            if self.last_progress is not None:
                for i in range(2):
                    if counts[i] > self.last_counts[i]:
                        self.last_progress[i] = stamp
        if self.last_sample_at is None or dt > 0:
            self.last_sample_at, self.last_counts = stamp, counts
        elif dt < 0 or counts != self.last_counts:
            return 'encoder_timestamp_invalid', None
        return None, (counts, max(0.,dt))

    @staticmethod
    def advance_pose(pose,distance,angle):
        """Integrate a forward differential-drive increment, X right/Y forward."""
        x,y,heading=pose
        half=angle/2
        scale=sin(half)/half if half else 1.
        return (x-distance*scale*sin(heading+half),y+distance*scale*cos(heading+half),heading+angle)

    def reference_pose(self, center_progress):
        pose=(0.,0.,0.)
        for i,segment in enumerate(self.segments[:self.index+1]):
            if segment.kind == 'EXIT_ADVANCE':
                break
            distance=segment.length_m*(min(1.,max(0.,center_progress)) if i==self.index else 1.)
            pose=self.advance_pose(pose,distance,distance*segment.curvature)
        return pose

    def motor_duty(self, targets, dt, now=None, *, allow_kick=True):
        if self.curves is None:
            return (0,0)
        output = []
        for i, speed in enumerate(targets):
            if speed <= 0:
                self.integral[i] = self.correction[i] = 0.
                self.wheel_started_at[i] = None
                self.startup_phase[i] = 'IDLE'
                output.append(0)
                continue
            base = feedforward(self.curves[i], speed)
            if now is not None:
                if self.wheel_started_at[i] is None:
                    self.wheel_started_at[i] = now
                elapsed = now-self.wheel_started_at[i]
                if allow_kick and elapsed < self.cfg['startup_kick_s']:
                    self.startup_phase[i] = 'KICK'
                    output.append(round(min(255,max(base,self.cfg['startup_kick_pwm']))))
                    continue
                if allow_kick and elapsed < self.cfg['startup_kick_s']+self.cfg['startup_settle_s']:
                    self.startup_phase[i] = 'SETTLE'
                    output.append(round(base))
                    continue
                self.startup_phase[i] = 'FEEDBACK'
            if dt > 0:
                error = speed-self.actual[i]
                limit = self.cfg['integral_pwm_limit']
                proposal = max(-limit,min(limit,self.integral[i]+self.cfg['ki_pwm_per_m']*error*dt))
                proportional = self.cfg['kp_pwm_per_mps']*error
                if 0 <= base+proportional+proposal <= 255:
                    self.integral[i] = proposal
                self.correction[i] = proportional+self.integral[i]
            output.append(round(max(0., min(255.,base+self.correction[i]))))
        return tuple(output)

    def straight_policy(self, segment, distance, soft):
        near = self.cfg['camera_offset_m']-self.cfg['marker_camera_half_depth_m']
        far = self.cfg['camera_offset_m']+self.cfg['marker_camera_half_depth_m']
        margin = self.cfg['marker_window_margin_m']
        in_marker = any(lo-far-margin <= distance <= hi-near+margin for lo,hi in segment.marker_intervals_m)
        in_arc_entry = distance >= segment.length_m-far
        if self.marker_window_active and not in_marker and self.reacquiring:
            self.reacquire_start_m = distance
        self.marker_window_active = in_marker
        self.arc_entry_window_active = in_arc_entry
        if soft is not None and not self.reacquiring:
            self.reacquiring = True
            self.reacquire_start_m = distance
            self.reacquire_good_frames = 0
        if not self.reacquiring:
            return 'STRAIGHT_FOLLOW',self.cfg['cruise_mps'],None
        self.reacquire_good_frames = self.reacquire_good_frames+1 if soft is None else 0
        if self.reacquire_good_frames >= self.cfg['reacquire_good_frames']:
            self.reacquiring = False
        elif not (in_marker or in_arc_entry) and distance-self.reacquire_start_m >= self.cfg['reacquire_distance_m']:
            return 'STOPPED',0.,'vision_reacquire_unavailable'
        if in_marker and soft is not None:
            state = 'STRAIGHT_MARKER_FALLBACK'
        elif in_arc_entry and soft is not None:
            state = 'STRAIGHT_ARC_APPROACH'
        else:
            state = 'VISION_REACQUIRE'
        return state,self.cfg['reacquire_mps'],None

    def arc_steering_boost(self, segment, travelled, nominal_goal):
        distance = sum(travelled)*self.mpp/2
        yaw = segment.direction*(travelled[1]-travelled[0])*self.mpp/self.effective_wheelbase(segment)
        target_yaw = abs(nominal_goal[1]-nominal_goal[0])*self.mpp/self.effective_wheelbase(segment)
        expected_yaw = min(target_yaw,distance/segment.radius_m)
        deficit = expected_yaw-yaw
        entry_fraction = max(0.,1.-distance/self.cfg['arc_entry_boost_distance_m'])
        exit_start = self.cfg['arc_exit_boost_start_fraction']
        exit_full = self.cfg['arc_exit_boost_full_fraction']
        exit_fraction = max(0.,min(1.,(yaw/target_yaw-exit_start)/(exit_full-exit_start)))
        exit_boost = min(self.cfg['arc_exit_boost_curvature']*exit_fraction,
                         max(0.,self.cfg['arc_yaw_feedback_gain']*deficit))
        boost = self.cfg['arc_entry_boost_curvature']*entry_fraction+self.cfg['arc_yaw_feedback_gain']*deficit+exit_boost
        return max(0.,min(self.cfg['arc_max_boost_curvature'],boost)),deficit,exit_boost

    def plan(self, vision, path, now, serial_state, *, encoder_sample=None, telemetry_sample=None, marker_suspected=False, frame=None, expected_width=None):
        if self.finished:
            return AutonomousDecision('STOPPED', stop_reason=self.status.get('stop_reason'))
        active = serial_state == SerialState.ARMED or (self.dry_run and serial_state == SerialState.LOCKED)
        if serial_state not in (SerialState.ARMED,SerialState.LOCKED):
            if self.started is not None:
                return self.stop('serial_'+serial_state.value.lower(), hardware=True)
            return AutonomousDecision('IDLE_LOCKED',stop_reason='serial_not_ready')
        previous_counts = self.last_counts
        error, sample = self.sample(encoder_sample,telemetry_sample,now)
        if error:
            return self.stop(error, hardware=True) if self.started is not None else AutonomousDecision('IDLE_LOCKED',stop_reason=error)
        counts, dt = sample
        soft = self.vision_quality(vision,path,now,marker_suspected)
        if not active:
            # Operator ARM confirms the axle is positioned at the selected SVG arc tangent.
            self.status.update(robot_mode='EXPERIMENTAL_CORNER_MODE',arc_fallback_state='WAIT_ARM',
                               soft_fault_reason=soft,hardware_fault_reason=None)
            if soft is not None or self.curves is None:
                self.prepared = False
                return AutonomousDecision('IDLE_LOCKED',stop_reason=soft or 'feedforward_calibration_required')
            self.prepared = True
            return AutonomousDecision('READY',self.motor_duty((self.cfg['cruise_mps'],)*2,0.))
        if self.started is None:
            if soft is not None and not self.prepared:
                return AutonomousDecision('IDLE_LOCKED',stop_reason=soft) if self.dry_run else self.stop('arc_start_unconfirmed',soft=soft)
            self.started, self.baseline = now, counts
            self.last_progress = [now,now]
        segment = self.segments[self.index]
        track = self.effective_wheelbase(segment)
        distances = segment.wheel_distances(track)
        svg_goal = tuple(round(v/self.mpp) for v in distances)
        nominal_goal = svg_goal
        entry_yaw = self.entry_yaw_pulses if segment.kind == 'ARC' else 0
        entry_angle = entry_yaw*self.mpp/self.cfg['wheelbase_m']
        if segment.kind == 'ARC' and track != self.cfg['wheelbase_m']:
            remaining_angle = pi-segment.direction*entry_angle
            if remaining_angle <= 0:
                return self.stop('arc_entry_heading_invalid',soft=soft)
            inner = round(remaining_angle*(segment.radius_m-track/2)/self.mpp)
            differential = round(remaining_angle*track/self.mpp)
            nominal_goal = (inner+differential,inner)
        elif segment.kind == 'ARC' and entry_yaw:
            arc_yaw_pulses = abs(svg_goal[1]-svg_goal[0])
            remaining = arc_yaw_pulses-segment.direction*entry_yaw
            if remaining <= 0:
                return self.stop('arc_entry_heading_invalid',soft=soft)
            nominal_goal = tuple(round(v*remaining/arc_yaw_pulses) for v in svg_goal)
        goal = nominal_goal
        travelled = tuple(a-b for a,b in zip(counts,self.baseline))
        yaw = (travelled[1]-travelled[0])*self.mpp/track
        yaw_error_pulses = (nominal_goal[1]-nominal_goal[0])-(travelled[1]-travelled[0])
        yaw_complete = segment.kind != 'ARC' or abs(yaw_error_pulses) <= (1 if self.dry_run else 0)
        if segment.kind == 'ARC' and not yaw_complete:
            # Preserve the SVG wheel-distance difference when a wheel overshoots.
            # Both counters remain forward-only; never declare an underturned arc complete.
            extra = max(0, travelled[0]-nominal_goal[0], travelled[1]-nominal_goal[1])
            goal = tuple(n+extra for n in nominal_goal)
        projected_overrun = (sum(goal)-sum(nominal_goal))*self.mpp/2
        actual_overrun = max(0.,(sum(travelled)-sum(nominal_goal))*self.mpp/2)
        progress = tuple(n/g for n,g in zip(travelled,goal))
        center_progress = sum(travelled)/sum(nominal_goal)
        straight_segment = segment.kind in ('APPROACH','STRAIGHT','EXIT_ADVANCE')
        reference=self.reference_pose(center_progress)
        self.status = {'robot_mode':'EXPERIMENTAL_CORNER_MODE','corner_id':segment.corner_id or None,
                       'segment_index':self.index,'corner_progress':min(1.0,center_progress if straight_segment else min(progress)),
                       'segment_kind':segment.kind,'segment_baseline_counts':self.baseline,
                       'encoder_counts':counts,'encoder_sample_age_ms':1000*(now-encoder_sample[0]),
                       'arc_target_pulses':nominal_goal,'arc_svg_target_pulses':svg_goal,
                       'arc_effective_target_pulses':goal,'arc_travelled_pulses':travelled,
                       'arc_entry_yaw_deg':entry_angle*180/pi,
                       'arc_total_yaw_deg':(yaw+entry_angle)*180/pi,
                       'arc_yaw_deg':yaw*180/pi,'arc_yaw_error_deg':yaw_error_pulses*self.mpp/track*180/pi,
                       'arc_raw_encoder_yaw_deg':(travelled[1]-travelled[0])*self.mpp/self.cfg['wheelbase_m']*180/pi,
                       'effective_wheelbase_m':track,
                       'arc_yaw_correction':goal!=nominal_goal,
                       'arc_center_overrun_m':actual_overrun,'exit_advance_m':self.exit_advance_m,
                       'odometry_pose_m_rad':self.odometry_pose,'svg_reference_pose_m_rad':reference,
                       'odometry_position_error_m':[self.odometry_pose[i]-reference[i] for i in range(2)],
                       'reacquire_good_frames':self.reacquire_good_frames,
                       'completed_segments':list(self.completed_segments),
                       'actual_velocity':self.actual,'soft_fault_reason':soft,'hardware_fault_reason':None,
                       'stop_module':None,'stop_reason':None}
        if segment.kind == 'ARC' and max(projected_overrun,actual_overrun) > self.cfg['arc_max_center_overrun_m']:
            return self.stop('arc_yaw_correction_distance_limit',soft=soft)
        reached = (center_progress >= 1 if straight_segment else
                   all(n >= g for n,g in zip(travelled,nominal_goal)) and yaw_complete)
        if reached:
            self.completed_segments.append({'segment_index':self.index,'corner_id':segment.corner_id or None,
                                            'target_pulses':nominal_goal,'actual_pulses':travelled,
                                            'yaw_rad':yaw})
            self.status['completed_segments'] = list(self.completed_segments)
            self.status['arc_fallback_state'] = 'VISION_REACQUIRE'
            if (segment.kind == 'ARC' and segment.corner_id == 2
                    and len(self.segments) <= 2 and self.index+1 == len(self.segments)):
                # Project the remaining displacement onto the SVG exit tangent.
                x,y,heading = reference
                current_x,current_y,_ = self.odometry_pose
                remaining = (x-current_x)*-sin(heading)+(y-current_y)*cos(heading)
                limit = self.cfg['right_arc_exit_advance_max_m']
                tolerance = self.cfg['right_arc_exit_advance_tolerance_m']
                if tolerance < remaining <= limit and not marker_suspected:
                    pulses = min(round(remaining/self.mpp),int(limit/self.mpp))
                    self.exit_advance_m = pulses*self.mpp
                    self.segments = (*self.segments,Segment('EXIT_ADVANCE',self.exit_advance_m))
                elif remaining > limit:
                    return self.stop('arc_exit_advance_distance_limit',soft=soft)
                elif remaining > tolerance and marker_suspected:
                    return self.stop('arc_exit_marker_suspected',soft=soft)
            if self.index+1 == len(self.segments):
                self.finished = True
                self.status.update(stop_reason='experimental_route_complete',stop_module='experimental_corner',target_velocity=[0.,0.])
                return AutonomousDecision('VISION_REACQUIRE',stop_reason='experimental_route_complete')
            self.index += 1
            # Each segment has a different speed ratio. Do not carry PI error
            # accumulated while driving straight into the first curve command.
            self.integral = [0.,0.]
            self.correction = [0.,0.]
            if straight_segment:
                # Locate the center-distance crossing within the latest encoder sample.
                # The wheels need not have identical counts at the tangent.
                excess = sum(travelled)-sum(nominal_goal)
                increments = tuple(a-b for a,b in zip(counts,previous_counts or counts))
                left_excess = round(excess*increments[0]/sum(increments)) if sum(increments) else 0
                crossing = (counts[0]-left_excess, counts[1]-(excess-left_excess))
                self.entry_yaw_pulses = (crossing[1]-self.baseline[1])-(crossing[0]-self.baseline[0])
                self.baseline = crossing
            else:
                self.baseline = counts
            self.reacquiring = segment.kind == 'ARC'
            self.reacquire_good_frames = 0
            self.reacquire_start_m = 0.
            self.marker_window_active = False
            self.arc_entry_window_active = False
            # Evaluate the next segment on this same sample; no zero PWM between segments.
            return self.plan(vision,path,now,serial_state,encoder_sample=encoder_sample,telemetry_sample=telemetry_sample,
                             marker_suspected=marker_suspected,frame=frame,expected_width=expected_width)
        if not self.dry_run and not self.started_motion:
            self.started_motion = all(n > 0 for n in travelled)
            if not self.started_motion and now-self.started >= self.cfg['startup_progress_s']:
                return self.stop('encoder_startup_no_progress',hardware=True,soft=soft)
        right_arc = segment.kind == 'ARC' and segment.direction == -1
        late_region = (segment.kind == 'EXIT_ADVANCE' or
                       (right_arc and center_progress >= self.cfg['right_arc_vision_start']))
        late_curvature = None
        edge_alignment = False
        candidate,rejection,source = None,None,None
        if late_region:
            candidate,rejection = self.late_vision_curvature(vision,path,now,marker_suspected,frame,expected_width)
            if candidate is not None:
                source = 'LOOKAHEAD'
        if candidate is None and right_arc:
            candidate = self.right_edge_curvature(vision,path,now,marker_suspected,frame,expected_width)
            if candidate is not None:
                source,rejection = 'RIGHT_EDGE',None
        if late_region or right_arc:
            self.late_vision_rejection = rejection
            frame_id = path.command.frame_id
            if candidate is None:
                self.late_vision_frames = 0
            elif frame_id != self.late_vision_frame_id:
                self.late_vision_frames = (self.late_vision_frames+1 if source == self.late_vision_source else 1)
            self.late_vision_frame_id = frame_id
            self.late_vision_source = source
            confirmations = 2 if source == 'RIGHT_EDGE' else self.cfg['right_arc_vision_confirm_frames']
            if candidate is not None and self.late_vision_frames >= confirmations:
                late_curvature = candidate
                edge_alignment = source == 'RIGHT_EDGE'
                soft = None
            elif late_region or candidate is not None:
                soft = soft or rejection or 'late_vision_confirming'
        else:
            self.late_vision_frames = 0
            self.late_vision_frame_id = None
            self.late_vision_source = None
            self.late_vision_rejection = None
        self.status['soft_fault_reason'] = soft
        speed = self.cfg['cruise_mps']
        right_exit = (segment.kind == 'ARC' and segment.direction == -1
                      and center_progress >= self.cfg['right_arc_exit_slow_start'])
        if right_exit:
            fraction = min(1.,(center_progress-self.cfg['right_arc_exit_slow_start']) /
                           (1.-self.cfg['right_arc_exit_slow_start']))
            speed += fraction*(self.cfg['right_arc_exit_mps']-speed)
        if segment.kind == 'ARC':
            state = ('ARC_EDGE_ALIGN' if edge_alignment else 'ARC_VISION_ALIGN') if late_curvature is not None else ('ARC_FOLLOW' if soft is None else 'ARC_FALLBACK')
            if late_curvature is not None:
                speed = min(speed,self.cfg['right_arc_exit_mps'])
        elif segment.kind == 'EXIT_ADVANCE':
            if marker_suspected:
                return self.stop('arc_exit_marker_suspected',soft=soft)
            state,speed = 'EXIT_ADVANCE',self.cfg['reacquire_mps']
        elif segment.kind == 'APPROACH':
            # The operator measured this straight distance from the axle to the
            # selected SVG tangent. Encoder progress, not a transient visual
            # rejection, determines when the approach is complete.
            state = 'APPROACH' if soft is None else 'APPROACH_FALLBACK'
            if soft is not None:
                speed = self.cfg['reacquire_mps']
        else:
            state,speed,reason = self.straight_policy(segment,sum(travelled)*self.mpp/2,soft)
            if reason:
                return self.stop(reason,soft=soft)
        correction = 0.0
        if soft is None and late_curvature is None:
            limit = self.cfg['vision_correction_curvature']
            correction = max(-limit,min(limit,path.command.target_curvature-segment.curvature))
        exit_lateral = None
        exit_alignment_source = None
        if segment.kind == 'EXIT_ADVANCE':
            # Aim towards the SVG exit straight in the current robot frame.
            # Positive lateral error is to the vehicle's right.
            ref_x,ref_y,ref_heading = reference
            x,y,heading = self.odometry_pose
            exit_lateral = (ref_x-x)*cos(ref_heading)+(ref_y-y)*sin(ref_heading)
            limit = self.cfg['exit_advance_alignment_max_curvature']
            lookahead = self.cfg['exit_advance_alignment_lookahead_m']
            if late_curvature is not None:
                correction = late_curvature
                exit_alignment_source = 'VISION'
            else:
                desired_heading = ref_heading-atan2(exit_lateral,lookahead)
                delta = desired_heading-heading
                correction = 2*sin(atan2(sin(delta),cos(delta)))/lookahead
                exit_alignment_source = 'ODOMETRY'
            correction = max(-limit,min(limit,correction))
        boost, yaw_deficit, exit_boost = (self.arc_steering_boost(segment,travelled,nominal_goal)
                                         if segment.kind == 'ARC' else (0.,0.,0.))
        if segment.kind == 'ARC' and late_curvature is not None:
            correction = late_curvature-segment.curvature
            boost = exit_boost = 0.
        curvature = segment.curvature+correction+segment.direction*boost
        targets = [speed*(1+side*curvature*track/2) for side in (-1,1)]
        # Equal fractional arc progress limits drift even as wheel speeds differ.
        skew = (progress[1]-progress[0])*segment.length_m*self.cfg['progress_gain']
        limit = self.cfg['max_progress_correction_mps']
        skew = max(-limit,min(limit,skew)) if segment.kind != 'EXIT_ADVANCE' and late_curvature is None else 0.
        targets = [max(0.,targets[0]+skew),max(0.,targets[1]-skew)]
        for i in range(2):
            if not straight_segment and travelled[i] >= goal[i]:
                targets[i] = 0.
            if not self.dry_run and targets[i] > 0 and now-self.last_progress[i] >= self.cfg['stall_s']:
                return self.stop('left_stall' if i == 0 else 'right_stall',hardware=True,soft=soft)
        duty = self.motor_duty(targets,dt,now,allow_kick=not (right_exit or segment.kind == 'EXIT_ADVANCE'))
        pwm_trim = [0,0]
        yaw_pwm = 0
        right_inner_trim = 0
        right_yaw_trim = 0
        right_outer_yaw = 0
        right_late_yaw = 0
        if boost and any(duty):
            fraction = boost/self.cfg['arc_max_boost_curvature']
            outside = 1 if segment.direction > 0 else 0
            inside = 1-outside
            pwm_trim[outside] = round(self.cfg['arc_outer_pwm_boost']*fraction)
            pwm_trim[inside] = -round(self.cfg['arc_inner_pwm_trim']*fraction)
            yaw_pwm = round(min(self.cfg['arc_yaw_pwm_max'],
                                self.cfg['arc_yaw_pwm_gain']*max(0.,yaw_deficit)))
            pwm_trim[outside] += yaw_pwm
            pwm_trim[inside] -= yaw_pwm
        elif segment.kind == 'EXIT_ADVANCE':
            yaw_pwm = round(-self.cfg['exit_advance_alignment_pwm_max']*correction /
                            self.cfg['exit_advance_alignment_max_curvature'])
            pwm_trim = [yaw_pwm,-yaw_pwm]
        elif segment.kind == 'APPROACH':
            heading_error = travelled[1]-travelled[0]
            limit = self.cfg['approach_heading_pwm_max']
            yaw_pwm = round(max(-limit,min(limit,self.cfg['approach_heading_pwm_gain']*heading_error)))
            pwm_trim = [yaw_pwm,-yaw_pwm]
        if segment.kind == 'ARC' and segment.direction == -1 and targets[1] > 0 and late_curvature is None:
            distance = sum(travelled)*self.mpp/2
            entry_fraction = max(0.,1.-distance/self.cfg['arc_entry_boost_distance_m'])
            overspeed = max(0.,self.actual[1]-targets[1])
            entry_trim = self.cfg['right_arc_entry_inner_trim']*entry_fraction
            speed_trim = min(self.cfg['right_arc_inner_overspeed_max'],
                             self.cfg['right_arc_inner_overspeed_gain']*overspeed)
            # Reduce right-wheel drive only while turning too slowly or entering the arc.
            if yaw_deficit > 0 or entry_fraction > 0:
                right_yaw_trim = round(min(self.cfg['right_arc_yaw_trim_max'],
                                           self.cfg['right_arc_yaw_trim_gain']*max(0.,yaw_deficit)))
                right_inner_trim = round(entry_trim+speed_trim)+right_yaw_trim
                pwm_trim[1] -= right_inner_trim
        if segment.kind == 'ARC' and segment.direction == -1 and targets[0] > 0 and targets[1] > 0 and late_curvature is None:
            # Balance the yaw correction across both wheels to avoid adding cruise duty.
            # Keep terminal single-wheel correction separate.
            right_outer_yaw = round(min(self.cfg['right_arc_outer_yaw_max'],
                                        self.cfg['right_arc_outer_yaw_gain']*max(0.,yaw_deficit)))
            if center_progress >= self.cfg['right_arc_late_yaw_start']:
                fraction = min(1.,(center_progress-self.cfg['right_arc_late_yaw_start'])/.15)
                right_late_yaw = round(fraction*min(self.cfg['right_arc_late_yaw_max'],
                                                   self.cfg['right_arc_late_yaw_gain']*max(0.,yaw_deficit)))
            differential_trim = right_outer_yaw+right_late_yaw
            pwm_trim[0] += differential_trim
            pwm_trim[1] -= differential_trim
        if edge_alignment and targets[0] > 0 and targets[1] > 0:
            edge_trim = round(self.cfg['right_arc_edge_pwm_max']*min(1.,max(0.,(-late_curvature-4.)/4.)))
            pwm_trim[0] += edge_trim
            pwm_trim[1] -= edge_trim
        pwm_trim = [trim if phase == 'FEEDBACK' else 0 for trim,phase in zip(pwm_trim,self.startup_phase)]
        duty = tuple(max(0,min(255,value+trim)) if value else 0 for value,trim in zip(duty,pwm_trim))
        self.status.update(arc_fallback_state=state,target_velocity=targets,pwm=duty,vision_correction_curvature=correction,
                           arc_steering_boost_per_m=boost,arc_progress_yaw_error_deg=yaw_deficit*180/pi,
                           arc_exit_boost_per_m=exit_boost,
                           arc_pwm_trim=pwm_trim,arc_yaw_pwm_adjustment=yaw_pwm,
                           right_arc_inner_trim=right_inner_trim,right_arc_yaw_trim=right_yaw_trim,
                           right_arc_outer_yaw_pwm=right_outer_yaw,right_arc_paired_inner_yaw_pwm=-right_outer_yaw,
                           right_arc_late_yaw_pwm=right_late_yaw,
                           right_arc_exit_slow=right_exit,exit_alignment_source=exit_alignment_source,
                           late_vision_confirmed=late_curvature is not None,late_vision_frames=self.late_vision_frames,
                           late_vision_rejection=self.late_vision_rejection,late_vision_curvature=late_curvature,
                           late_vision_source=self.late_vision_source,
                           exit_lateral_error_m=exit_lateral,exit_alignment_curvature=correction if exit_lateral is not None else None,
                           reacquire_good_frames=self.reacquire_good_frames,expected_marker_window=self.marker_window_active,
                           expected_arc_entry_window=self.arc_entry_window_active,
                           wheel_startup_phase=list(self.startup_phase),
                           reacquire_start_m=self.reacquire_start_m)
        return AutonomousDecision(state,duty,raw_pwm=duty,pwm_mapping_mode='ENCODER_VELOCITY_EXPERIMENTAL')
