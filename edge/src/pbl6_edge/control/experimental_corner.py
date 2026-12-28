"""Explicit SVG-referenced forward trial. All motion still passes through SerialService."""
from dataclasses import dataclass, replace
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
    for key in tuple(cfg):
        if key.startswith('right_arc_') and key != 'right_arc_effective_wheelbase_m':
            cfg.setdefault(key.removeprefix('right_'),cfg[key])
    cfg.setdefault('left_arc_effective_wheelbase_m',cfg['wheelbase_m'])
    cfg.setdefault('straight_alignment_max_curvature',3.)
    cfg.setdefault('straight_alignment_offset_m',.015)
    cfg.setdefault('straight_alignment_mps',.08)
    cfg.setdefault('straight_min_mps',.10)
    cfg.setdefault('straight_entry_distance_correction_max_m',.10)
    cfg.setdefault('straight_stall_assist_s',.30)
    cfg.setdefault('straight_stall_assist_pwm',210)
    cfg.setdefault('straight_stall_assist_max_pwm',240)
    cfg.setdefault('straight_stall_step_pwm',10)
    cfg.setdefault('straight_stall_step_s',.30)
    cfg.setdefault('straight_yaw_pwm_gain',80.)
    cfg.setdefault('straight_yaw_pwm_max',24)
    cfg.setdefault('straight_yaw_memory_s',1.)
    cfg.setdefault('straight_alignment_pwm_max',12)
    for key, value in cfg.items():
        if key == 'arc_exit_boost_curvature' and type(value) in (int,float) and value == 0:
            continue
        if key not in ('version','mode','svg') and (type(value) not in (int,float) or not isfinite(value) or value <= 0):
            raise ValueError(f'Invalid experimental parameter {key}')
    if not (cfg['wheelbase_m'] == .13 and cfg['wheel_diameter_m'] == .065 and cfg['pulses_per_turn'] == 20
            and .13 <= cfg['right_arc_effective_wheelbase_m'] <= .16
            and .13 <= cfg['left_arc_effective_wheelbase_m'] <= .16
            and cfg['camera_offset_m'] == .15 and cfg['cruise_mps'] <= .15
            and type(cfg['startup_kick_pwm']) is int and 0 < cfg['startup_kick_pwm'] <= 255
            and cfg['startup_kick_s'] <= .4 and cfg['startup_settle_s'] <= .2
            and cfg['encoder_max_age_s'] <= .5 and cfg['startup_progress_s'] <= 1
            and cfg['stall_s'] <= 2.5 and cfg['vision_confidence'] <= 1
            and cfg['reacquire_mps'] <= cfg['cruise_mps'] and cfg['reacquire_distance_m'] <= .15
            and cfg['straight_alignment_max_curvature'] <= 3
            and cfg['straight_alignment_pwm_max'] <= 12
            and .01 <= cfg['straight_alignment_offset_m'] <= .03
            and cfg['reacquire_mps'] <= cfg['straight_alignment_mps'] <= cfg['cruise_mps']
            and cfg['reacquire_mps'] <= cfg['straight_min_mps'] <= cfg['cruise_mps']
            and cfg['straight_entry_distance_correction_max_m'] <= .10
            and .2 <= cfg['straight_stall_assist_s'] <= .5
            and cfg['straight_stall_assist_pwm'] <= cfg['startup_kick_pwm']
            and cfg['straight_stall_assist_pwm'] <= cfg['straight_stall_assist_max_pwm'] <= 240
            and cfg['straight_stall_step_pwm'] <= 15 and .2 <= cfg['straight_stall_step_s'] <= 1
            and cfg['straight_yaw_pwm_gain'] <= 120 and cfg['straight_yaw_pwm_max'] <= 30
            and .5 <= cfg['straight_yaw_memory_s'] <= 2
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
            and cfg['arc_entry_inner_trim'] <= 16
            and cfg['arc_inner_overspeed_gain'] <= 450
            and cfg['arc_inner_overspeed_max'] <= 36
            and cfg['arc_yaw_trim_gain'] <= 48
            and cfg['arc_yaw_trim_max'] <= 20
            and cfg['arc_outer_yaw_gain'] <= 67
            and cfg['arc_outer_yaw_max'] <= 20
            and .50 <= cfg['arc_exit_slow_start'] < 1
            and .4 <= cfg['arc_late_yaw_start'] <= .6
            and cfg['arc_late_yaw_gain'] <= 60
            and cfg['arc_late_yaw_max'] <= 12
            and .4 <= cfg['arc_vision_start'] <= .6
            and cfg['arc_vision_max_curvature'] <= 6
            and type(cfg['arc_vision_confirm_frames']) is int
            and 2 <= cfg['arc_vision_confirm_frames'] <= 5
            and 6 <= cfg['arc_edge_max_curvature'] <= 8
            and cfg['arc_edge_pwm_max'] <= 16
            and .08 <= cfg['arc_exit_mps'] <= cfg['cruise_mps']
            and .025 <= cfg['arc_terminal_inner_mps'] <= .045
            and 0 < cfg['arc_exit_advance_tolerance_m'] < cfg['arc_exit_advance_max_m'] <= .10
            and .10 <= cfg['exit_advance_alignment_lookahead_m'] <= .20
            and cfg['exit_advance_alignment_max_curvature'] <= 2.5
            and cfg['exit_advance_alignment_pwm_max'] <= 28):
        raise ValueError('Experimental arc steering boost exceeds trial bounds')
    if selection == 'mission':
        # The initial span is a rolling control horizon, not a planned route.
        return cfg, (Segment('STRAIGHT', 1.0),)
    if selection == 'marker':
        if type(approach_mm) is not int or not 150 <= approach_mm <= 1000:
            raise ValueError('Marker trial distance must be 150-1000 mm')
        return cfg,(Segment('APPROACH',approach_mm/1000),)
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


# One step is at least one encoder pulse of wheel difference.
ARC_SEARCH_STEP_RAD = 5*pi/180
# Part of the encoder goal after which the camera may end a turn.
ARC_VISION_EXIT_FRACTION = .60
# The whole stripe is inside the image up to this lateral offset.
ARC_EXIT_LINE_LATERAL_M = .050
ARC_EXIT_LINE_FRAMES = 3
ARC_VISION_PWM_DIFFERENCE = 100
# Extra marker passage allowed once all three END bars are recorded.
END_RUN_OUT_M = .06
# How far a straight line may be followed from its last sighting.
LINE_MEMORY_M = .25
LINE_FORWARD_M = .16


class ExperimentalCornerController:
    def __init__(self, cfg, segments, curves=None, *, dry_run=False, dynamic=False):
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
        self.straight_entry_offset_m = 0.
        self.straight_heading_anchor = None
        self.line_memory = None
        self.yaw_shortfall = 0.
        self.yaw_shortfall_pose = None
        self.late_vision_frames = 0
        self.late_vision_frame_id = None
        self.late_vision_source = None
        self.late_vision_rejection = None
        self.finished = False
        self.dynamic = dynamic
        self.dynamic_arc_heading = None
        self.arc_search_rad = 0.
        self.arc_line_frames = self.arc_aligned_frames = 0
        self.arc_line_frame_id = None
        self.curve_candidate = 0
        self.curve_frames = 0
        self.curve_last_frame = None
        self.dynamic_entry = None
        self.dynamic_entry_log = None
        self.support_frames = 0
        self.support_last_frame = None
        self.support_advance = None
        self.dynamic_exit_heading = None
        self.observed_marker_start = None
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
        limit = self.cfg['arc_vision_max_curvature']
        return max(-limit,min(limit,curvature)),None

    def edge_curvature(self, vision, path, now, marker, frame, expected_width, direction):
        # Verify the visible full stripe and clipped continuation on the turn side.
        if (frame is None or not expected_width or marker
                or vision.tracking_state not in (TrackingState.TRACKING,TrackingState.DEGRADED)
                or vision.reason == 'stale_frame' or path.command.frame_id != vision.frame_id
                or not 0 <= now-path.command.timestamp <= .18
                or path.geometry.coordinate_space != CoordinateSpace.GROUND_SPACE):
            return None
        height,width = frame.shape[:2]
        def edge_x(x):
            return x if direction < 0 else width-1-x

        verified = self.black_line_rows(vision,frame,expected_width)
        normal = sorted((p for p in path.geometry.centerline_points if not p.partial and p.row in verified
                         and p.row >= height*.5 and edge_x(p.image_x) >= width*.65
                         and isfinite(p.right) and isfinite(p.forward)
                         and -direction*p.right > 0 and p.forward > 0),key=lambda p:p.row,reverse=True)
        if len(normal) < 2:
            return None
        near,next_point = normal[:2]
        if not 0 < near.row-next_point.row <= 50 or edge_x(next_point.image_x) <= edge_x(near.image_x):
            return None
        for row in vision.scanline_results:
            if (row.state != ScanlineState.PARTIAL_LINE or row.quality < .55
                    or not 0 <= row.y < next_point.row or next_point.row-row.y > 96):
                continue
            if direction < 0 and row.left_edge is not None and row.right_edge is None:
                boundary = row.left_edge
                pixels = frame[row.y,boundary:width,:]
            elif direction > 0 and row.right_edge is not None and row.left_edge is None:
                boundary = width-1-row.right_edge
                pixels = frame[row.y,:row.right_edge+1,:]
            else:
                continue
            if (not 0 <= boundary < width or width-boundary < .20*expected_width
                    or edge_x(next_point.image_x) > boundary+expected_width/2):
                continue
            pixels = pixels.astype(np.int16)
            high,low = pixels.max(axis=1),pixels.min(axis=1)
            if float(np.mean((high <= 145)&((high-low) <= 50))) >= .60:
                radius = hypot(near.right,near.forward)
                magnitude = 2*abs(near.right)/(radius**2)
                return direction*min(self.cfg['arc_edge_max_curvature'],max(4.,magnitude))
        return None

    def right_edge_curvature(self, vision, path, now, marker, frame, expected_width):
        return self.edge_curvature(vision,path,now,marker,frame,expected_width,-1)

    def straight_observation(self, vision, path, now, frame, expected_width):
        # Normal scanline support remains usable when other rows contain a marker.
        if (frame is None or not expected_width or vision.tracking_state not in (TrackingState.TRACKING,TrackingState.DEGRADED)
                or vision.reason == 'stale_frame' or vision.frame_id != path.command.frame_id
                or not 0 <= now-path.command.timestamp <= .18
                or path.geometry.coordinate_space != CoordinateSpace.GROUND_SPACE):
            return None
        rows = self.black_line_rows(vision,frame,expected_width)
        points = sorted((p for p in path.geometry.centerline_points if p.row in rows and not p.partial
                         and p.quality >= .55 and isfinite(p.right) and isfinite(p.forward) and p.forward > 0),
                        key=lambda p:p.forward)
        if len(points) < 3:
            return None
        # Require a contiguous, nearly linear set of real observations.
        group = [points[0]]
        groups = []
        for point in points[1:]:
            if 0 < point.forward-group[-1].forward and abs(point.row-group[-1].row) <= 49:
                group.append(point)
            else:
                groups.append(group)
                group = [point]
        groups.append(group)
        group = max(groups,key=len)
        if len(group) < 3:
            return None
        a,b = group[0],group[-1]
        slope = (b.right-a.right)/(b.forward-a.forward)
        if any(abs(p.right-(a.right+slope*(p.forward-a.forward))) > .012 for p in group):
            return None
        heading = -atan2(slope,1.)
        if abs(heading) > .45:
            return None
        target = min(group,key=lambda p:abs(p.forward-.16))
        curvature = -2*target.right/(target.right**2+target.forward**2)+sin(heading)/hypot(target.right,target.forward)
        return curvature,target.right,heading

    def straight_yaw_trim(self, correction, dt):
        """Extra PWM difference while the body turns less than requested.

        Below some PWM difference the caster and tires keep the car straight, so
        a fixed trim can have no effect at all. Accumulate the missing yaw.
        """
        x,y,theta = self.odometry_pose
        previous,self.yaw_shortfall_pose = self.yaw_shortfall_pose,(x,y,theta)
        self.yaw_shortfall *= max(0.,1.-dt/self.cfg['straight_yaw_memory_s'])
        if previous is not None:
            requested = correction*hypot(x-previous[0],y-previous[1])
            self.yaw_shortfall += requested-(theta-previous[2])
        if self.yaw_shortfall*correction <= 0:
            self.yaw_shortfall = 0.
        limit = self.cfg['straight_yaw_pwm_max']
        return round(max(-limit,min(limit,self.cfg['straight_yaw_pwm_gain']*self.yaw_shortfall)))

    def remember_line(self, lateral, heading):
        """Store the last verified straight line in odometry coordinates."""
        x,y,theta = self.odometry_pose
        self.line_memory = (x-LINE_FORWARD_M*sin(theta)+lateral*cos(theta),
                            y+LINE_FORWARD_M*cos(theta)+lateral*sin(theta),theta+heading,(x,y))

    def remembered_line(self, end_cluster=False):
        """Predict steering to the remembered line while bars or the image edge hide it."""
        if self.line_memory is None or self.dry_run:
            return None
        px,py,direction,(x0,y0) = self.line_memory
        x,y,theta = self.odometry_pose
        if hypot(x-x0,y-y0) > (LINE_MEMORY_M+.15 if end_cluster else LINE_MEMORY_M):
            return None
        heading = atan2(sin(direction-theta),cos(direction-theta))
        if abs(heading) > .8:
            return None
        dx,dy = px-x,py-y
        right,forward = dx*cos(theta)+dy*sin(theta),-dx*sin(theta)+dy*cos(theta)
        lateral = right-(LINE_FORWARD_M-forward)*sin(heading)/cos(heading)
        distance = hypot(lateral,LINE_FORWARD_M)
        return -2*lateral/distance**2+sin(heading)/distance,lateral,heading

    def effective_wheelbase(self, segment):
        # The effective track estimates loaded turning response; geometry is still 130 mm.
        if not self.dry_run and segment.kind in ('ARC','EXIT_ADVANCE'):
            key = 'left_arc_effective_wheelbase_m' if segment.direction > 0 else 'right_arc_effective_wheelbase_m'
            if self.dynamic and segment.direction < 0:
                return self.cfg.get('curve_right_effective_wheelbase_m',self.cfg[key])
            if self.dynamic and segment.direction > 0:
                # Mission tires slip more than in the single-corner calibration.
                return self.cfg.get('curve_left_effective_wheelbase_m',self.cfg[key])
            return self.cfg[key]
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

    def motor_duty(self, targets, dt, now=None, *, allow_kick=True, kick_pwm=None, kick_s=None):
        if self.curves is None:
            return (0,0)
        kick_pwm = self.cfg['startup_kick_pwm'] if kick_pwm is None else kick_pwm
        kick_s = self.cfg['startup_kick_s'] if kick_s is None else kick_s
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
                if allow_kick and elapsed < kick_s:
                    self.startup_phase[i] = 'KICK'
                    output.append(round(min(255,max(base,kick_pwm))))
                    continue
                if allow_kick and elapsed < kick_s+self.cfg['startup_settle_s']:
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

    def straight_policy(self, segment, distance, soft, *, observed_marker=False):
        near = self.cfg['camera_offset_m']-self.cfg['marker_camera_half_depth_m']
        far = self.cfg['camera_offset_m']+self.cfg['marker_camera_half_depth_m']
        margin = self.cfg['marker_window_margin_m']
        in_marker = observed_marker or any(lo-far-margin <= distance <= hi-near+margin for lo,hi in segment.marker_intervals_m)
        in_arc_entry = not self.dynamic and distance >= segment.length_m-far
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

    def observed_marker_policy(self, status, distance, now, *, current_support=True):
        """Permit a short, observed cluster passage without a mapped marker position."""
        if not self.dynamic or status is None:
            return False, None
        pending = bool(status.get('pending'))
        if (status.get('event') or {}).get('event') == 'marker_observed':
            # This cluster is committed. Bars still pending belong to the next
            # one, which gets its own passage limit.
            self.observed_marker_start = None
            return False, None
        if status.get('ready') and not pending:
            self.observed_marker_start = None
            return False, None
        if pending and status.get('confirmed_bar_count',0) >= 1 and self.observed_marker_start is None:
            self.observed_marker_start = (distance,now)
        if self.observed_marker_start is None:
            return False, None
        start_distance, start_time = self.observed_marker_start
        # The line stops at END, so the camera sees nothing before the axle
        # arrives. Three recorded bars justify that short, bounded run-out.
        end_cluster = pending and status.get('end_cluster') is True
        if distance-start_distance > self.cfg.get('marker_passage_max_m',.30)+(END_RUN_OUT_M if end_cluster else 0.):
            return False, 'observed_marker_passage_limit'
        if now-start_time > self.cfg.get('marker_passage_max_s',5.) and not current_support:
            return False, 'observed_marker_passage_limit'
        # A pending, confirmed cluster is current evidence; a transient loss of
        # that evidence returns to ordinary bounded vision reacquisition.
        return pending and status.get('confirmed_bar_count',0) >= 1 and (current_support or end_cluster), None

    def observe_dynamic_curve(self, vision, path, now, frame, width, marker):
        """Confirm a curve from fresh, supported ground geometry across frames."""
        estimate = path.geometry.curvature_estimate
        heading = path.geometry.heading_error_rad
        direction = 0
        minimum = self.cfg.get('curve_min_curvature_per_m',2.5)
        if (not marker and estimate is not None and heading is not None
                and all(isfinite(v) for v in (estimate, heading))
                and minimum <= abs(estimate) <= self.cfg.get('curve_max_curvature_per_m',7.)
                and abs(heading) >= self.cfg.get('curve_min_heading_rad',.25)
                and heading*estimate > 0):
            candidate, _ = self.late_vision_curvature(vision, path, now, marker, frame, width)
            if candidate is not None and abs(candidate) >= minimum and candidate*estimate > 0:
                direction = 1 if estimate > 0 else -1
        if vision.frame_id != self.curve_last_frame:
            self.curve_frames = self.curve_frames+1 if direction and direction == self.curve_candidate else int(bool(direction))
            self.curve_candidate, self.curve_last_frame = direction, vision.frame_id
        return direction if self.curve_frames >= self.cfg.get('curve_confirm_frames',3) else 0

    @staticmethod
    def clear_curve_approach(vision, path, now, marker):
        return (marker and not marker.get('pending') and marker.get('visible_bars') == 0
                and not marker.get('confirmed_bar_count') and not marker.get('event')
                and vision.tracking_state in (TrackingState.TRACKING,TrackingState.DEGRADED)
                and vision.reason != 'stale_frame' and path.command.frame_id == vision.frame_id
                and 0 <= now-path.command.timestamp <= .18)

    def station_curve_evidence(self, vision, path, now, frame, width, observation, direction):
        if not self.cfg['vision_confidence'] <= vision.confidence <= 1:
            return False
        if direction < 0:
            # S04 can be flagged as a wide marker. Require three verified
            # adjacent black rows pointing right, independent of that flag.
            if observation is None:
                return False
            steering,lateral,heading = observation
            return (lateral > 0 and heading <= -self.cfg['curve_min_heading_rad']
                    and self.cfg['curve_min_curvature_per_m'] <= -steering <= self.cfg['curve_max_curvature_per_m'])
        heading = path.geometry.heading_error_rad
        if heading is None or not isfinite(heading) or heading < self.cfg['curve_min_heading_rad']:
            return False
        estimate = path.geometry.curvature_estimate
        if estimate is not None and not 0 <= estimate <= self.cfg['curve_max_curvature_per_m']:
            return False
        steering, _ = self.late_vision_curvature(vision, path, now, False, frame, width)
        return steering is not None and steering >= self.cfg['curve_s02_min_steering_per_m']

    def arc_search_limit(self, segment):
        """Extra turn allowed after a completed arc that has not seen the line."""
        if not self.dynamic or self.dry_run or segment.kind != 'ARC':
            return 0.
        key = 'curve_left_search_max_deg' if segment.direction > 0 else 'curve_right_search_max_deg'
        return self.cfg.get(key,0.)*pi/180

    def arc_line_found(self, vision, path, now, frame, width, marker_status):
        """Return (exit line seen, body aligned with it), over consecutive frames."""
        if vision.frame_id != self.arc_line_frame_id:
            straight = self.straight_observation(vision,path,now,frame,width)
            # A stripe entering at the image side is lost again as soon as the turn
            # ends. Bars and single targets can be leaf photos beside the track.
            seen = straight is not None and abs(straight[1]) <= ARC_EXIT_LINE_LATERAL_M
            aligned = straight is not None and abs(straight[1]) <= .06 and abs(straight[2]) <= .25
            consecutive = self.arc_line_frame_id == vision.frame_id-1
            self.arc_line_frames = (self.arc_line_frames+1 if consecutive else 1) if seen else 0
            self.arc_aligned_frames = (self.arc_aligned_frames+1 if consecutive else 1) if aligned else 0
            self.arc_line_frame_id = vision.frame_id
        return self.arc_line_frames >= ARC_EXIT_LINE_FRAMES, self.arc_aligned_frames >= 2

    def arc_steering_boost(self, segment, travelled, nominal_goal, *, reference_curvature=None):
        distance = sum(travelled)*self.mpp/2
        yaw = segment.direction*(travelled[1]-travelled[0])*self.mpp/self.effective_wheelbase(segment)
        target_yaw = abs(nominal_goal[1]-nominal_goal[0])*self.mpp/self.effective_wheelbase(segment)
        curvature = 1/segment.radius_m if reference_curvature is None else abs(reference_curvature)
        expected_yaw = min(target_yaw,distance*curvature)
        deficit = expected_yaw-yaw
        entry_fraction = max(0.,1.-distance/self.cfg['arc_entry_boost_distance_m'])
        exit_start = self.cfg['arc_exit_boost_start_fraction']
        exit_full = self.cfg['arc_exit_boost_full_fraction']
        exit_fraction = max(0.,min(1.,(yaw/target_yaw-exit_start)/(exit_full-exit_start)))
        exit_boost = min(self.cfg['arc_exit_boost_curvature']*exit_fraction,
                         max(0.,self.cfg['arc_yaw_feedback_gain']*deficit))
        boost = self.cfg['arc_entry_boost_curvature']*entry_fraction+self.cfg['arc_yaw_feedback_gain']*deficit+exit_boost
        return max(0.,min(self.cfg['arc_max_boost_curvature'],boost)),deficit,exit_boost

    def plan(self, vision, path, now, serial_state, *, encoder_sample=None, telemetry_sample=None, marker_suspected=False, frame=None, expected_width=None, marker_ready=False, marker_speed=None, marker_kick=None, marker_status=None):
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
            if (soft is not None and not marker_ready) or self.curves is None:
                self.prepared = False
                return AutonomousDecision('IDLE_LOCKED',stop_reason=soft or 'feedforward_calibration_required')
            self.prepared = True
            return AutonomousDecision('READY',self.motor_duty((self.cfg['cruise_mps'],)*2,0.))
        if self.started is None:
            if soft is not None and not self.prepared and not marker_ready:
                return AutonomousDecision('IDLE_LOCKED',stop_reason=soft) if self.dry_run else self.stop('arc_start_unconfirmed',soft=soft)
            self.started, self.baseline = now, counts
            self.last_progress = [now,now]
        segment = self.segments[self.index]
        straight_evidence = None
        if segment.kind == 'STRAIGHT' or (marker_speed is not None and segment.kind == 'APPROACH'):
            straight_evidence = self.straight_observation(vision,path,now,frame,expected_width)
        entry_approach = False
        entry_heading_error = 0.
        if self.dynamic and segment.kind == 'STRAIGHT':
            distance = sum(a-b for a,b in zip(counts,self.baseline))*self.mpp/2
            direction = self.observe_dynamic_curve(vision,path,now,frame,expected_width,marker_suspected or marker_speed is not None)
            entry_direction = self.dynamic_entry[0] if self.dynamic_entry is not None else direction
            advance_key = 'curve_entry_advance_left_m' if entry_direction > 0 else 'curve_entry_advance_right_m'
            advance = self.cfg.get(advance_key,self.cfg.get('curve_entry_advance_m',0.))
            station = 's02' if self.cfg.get('after_s02') else 's04' if self.cfg.get('after_s04') else None
            if station and self.index == 0 and self.dynamic_entry is None:
                pulses = sum(a-b for a,b in zip(counts,self.baseline))/2
                goal = self.cfg[f'curve_{station}_entry_pulses']
                expected = 1 if station == 's02' else -1
                supported = (not direction and (station == 's02' or marker_suspected)
                             and self.cfg[f'curve_{station}_start_pulses'] <= pulses <= goal-1
                             and self.clear_curve_approach(vision,path,now,marker_status)
                             and self.station_curve_evidence(vision,path,now,frame,expected_width,straight_evidence,expected))
                if not supported:
                    self.support_frames = 0
                elif self.support_last_frame != vision.frame_id:
                    consecutive = self.support_last_frame == vision.frame_id-1
                    self.support_frames = self.support_frames+1 if consecutive else 1
                self.support_last_frame = vision.frame_id
                if self.support_frames >= self.cfg['curve_confirm_frames']:
                    direction = expected
                    # Phase 8 uses a 50 mm advance. Only shorten it when the
                    # latest calibrated handover point is closer than that.
                    remaining = (goal-pulses)*self.mpp
                    key = 'curve_entry_advance_left_m' if direction > 0 else 'curve_entry_advance_right_m'
                    advance = min(self.cfg.get(key,remaining),remaining)
                    if advance > 0:
                        self.support_advance = advance
            if self.support_advance is not None:
                advance = self.support_advance
            if direction and self.dynamic_entry is None and advance > 0:
                self.dynamic_entry = (direction,counts,now,vision.frame_id)
            if self.dynamic_entry is not None:
                confirmed_direction,entry_counts,entry_at,entry_frame = self.dynamic_entry
                entry_delta = tuple(a-b for a,b in zip(counts,entry_counts))
                advance_m = sum(entry_delta)*self.mpp/2
                raw_entry_yaw_pulses = entry_delta[1]-entry_delta[0]
                deadband = self.cfg.get('curve_entry_yaw_deadband_pulses',1)
                # At 20 pulses/revolution, one asymmetric count can be sampling
                # quantization alone. Preserve the calibrated arc goal in that case.
                effective_entry_yaw_pulses = 0 if abs(raw_entry_yaw_pulses) <= deadband else raw_entry_yaw_pulses
                entry_heading_error = effective_entry_yaw_pulses*self.mpp/self.cfg['wheelbase_m']
                if self.support_advance is not None and not self.clear_curve_approach(vision,path,now,marker_status):
                    self.dynamic_entry = self.support_advance = None
                    self.support_frames = 0
                    direction = 0
                elif marker_status and marker_status.get('confirmed_bar_count',0) > 0 and marker_status.get('pending'):
                    self.dynamic_entry = None
                    self.curve_frames = 0
                    direction = 0
                elif direction and direction != confirmed_direction:
                    return self.stop('dynamic_curve_direction_changed',soft=soft)
                elif now-entry_at > self.cfg.get('curve_entry_timeout_s',1.5):
                    return self.stop('dynamic_curve_entry_timeout',soft=soft)
                elif advance_m < advance:
                    entry_approach = True
                    direction = 0
                else:
                    direction = confirmed_direction
                    source = 'GEOMETRY'
                    if self.support_advance is not None:
                        source = 'S02_SUPPORTED_LEFT' if direction > 0 else 'S04_SUPPORTED_RIGHT'
                    self.dynamic_entry_log = {'confirmation_frame_id':entry_frame,'confirmation_counts':entry_counts,
                                              'source':source,
                                              'entry_counts':counts,'advance_m':advance_m,'target_advance_m':advance,
                                              'advance_elapsed_s':now-entry_at,'raw_entry_yaw_pulses':raw_entry_yaw_pulses,
                                              'effective_entry_yaw_pulses':effective_entry_yaw_pulses}
                    self.dynamic_entry = self.support_advance = None
            if direction:
                # Only the observed turn direction and the calibrated course radius
                # determine the next arc. No route order or count is assumed.
                corner_id = 1+sum(s.kind == 'ARC' for s in self.segments)
                radius = self.cfg.get('curve_radius_m',.25)
                self.segments = (*self.segments[:self.index], replace(segment,length_m=max(self.mpp,distance)),
                                 Segment('ARC',pi*radius,direction,radius,corner_id),Segment('STRAIGHT',1.0))
                self.index += 1
                self.line_memory = None
                self.baseline = counts
                self.entry_yaw_pulses = round(entry_heading_error*self.cfg['wheelbase_m']/self.mpp)
                # Yaw spent aligning on the preceding straight is not part of
                # this turn. The exit heading is measured from the arc entry.
                self.dynamic_arc_heading = self.odometry_pose[2]-entry_heading_error
                self.arc_search_rad = 0.
                self.arc_line_frames = self.arc_aligned_frames = 0
                self.arc_line_frame_id = None
                self.integral = [0.,0.]
                self.correction = [0.,0.]
                self.curve_frames = 0
                segment = self.segments[self.index]
            elif distance >= segment.length_m-.35:
                segment = replace(segment,length_m=segment.length_m+max(1.,distance-segment.length_m+1.))
                self.segments = (*self.segments[:self.index],segment,*self.segments[self.index+1:])
        track = self.effective_wheelbase(segment)
        distances = (segment.length_m+self.straight_entry_offset_m,)*2 if segment.kind == 'STRAIGHT' else segment.wheel_distances(track)
        svg_goal = tuple(round(v/self.mpp) for v in distances)
        nominal_goal = svg_goal
        entry_yaw = self.entry_yaw_pulses if segment.kind == 'ARC' else 0
        entry_angle = entry_yaw*self.mpp/self.cfg['wheelbase_m']
        yaw_trim = 0.
        if self.dynamic and segment.kind == 'ARC':
            trim_key = 'curve_left_exit_yaw_trim_deg' if segment.direction > 0 else 'curve_right_exit_yaw_trim_deg'
            yaw_trim = self.cfg.get(trim_key,0.)*pi/180
        reference_curvature = segment.curvature
        if segment.kind == 'ARC' and track != self.cfg['wheelbase_m']:
            remaining_angle = pi-segment.direction*entry_angle+self.arc_search_rad
            if remaining_angle <= 0:
                return self.stop('arc_entry_heading_invalid',soft=soft)
            inner = round(remaining_angle*(segment.radius_m-track/2)/self.mpp)
            differential = round(remaining_angle*track/self.mpp)
            nominal_goal = (inner,inner+differential) if segment.direction > 0 else (inner+differential,inner)
        elif segment.kind == 'ARC' and entry_yaw:
            arc_yaw_pulses = abs(svg_goal[1]-svg_goal[0])
            remaining = arc_yaw_pulses-segment.direction*entry_yaw
            if remaining <= 0:
                return self.stop('arc_entry_heading_invalid',soft=soft)
            nominal_goal = tuple(round(v*remaining/arc_yaw_pulses) for v in svg_goal)
        if yaw_trim:
            # Correct measured physical overrotation by reducing differential
            # travel while retaining the calibrated center-distance goal.
            remaining_angle = pi-yaw_trim-segment.direction*entry_angle+self.arc_search_rad
            differential = round(remaining_angle*track/self.mpp)
            inner = round((sum(nominal_goal)-differential)/2)
            nominal_goal = (inner,inner+differential) if segment.direction > 0 else (inner+differential,inner)
            reference_curvature = segment.direction*(pi-yaw_trim)/segment.length_m
        goal = nominal_goal
        travelled = tuple(a-b for a,b in zip(counts,self.baseline))
        yaw = (travelled[1]-travelled[0])*self.mpp/track
        yaw_error_pulses = (nominal_goal[1]-nominal_goal[0])-(travelled[1]-travelled[0])
        both_reached = all(n >= g for n,g in zip(travelled,nominal_goal))
        yaw_complete = segment.kind != 'ARC' or abs(yaw_error_pulses) <= (1 if self.dry_run else 0)
        # At S02 a single extra outer count can otherwise pin the right
        # wheel while the left motor tries to overcome static friction alone.
        # Hand off to bounded exit alignment only after both goals are met.
        exit_overshoot = (self.dynamic and not self.dry_run and self.cfg.get('after_s02',False)
                          and segment.kind == 'ARC' and segment.corner_id == 1 and segment.direction == 1
                          and self.cfg.get('curve_s02_exit_overshoot_pulses',0) == 1
                          and yaw_error_pulses == -1 and both_reached)
        yaw_complete = yaw_complete or exit_overshoot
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
        reference_progress = ((sum(travelled)*self.mpp/2-self.straight_entry_offset_m)/segment.length_m
                              if segment.kind == 'STRAIGHT' else center_progress)
        reference=self.reference_pose(reference_progress)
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
                       'mission_arc_yaw_trim_deg':yaw_trim*180/pi,
                       'effective_wheelbase_m':track,
                       'arc_yaw_correction':goal!=nominal_goal,
                       'arc_search_deg':self.arc_search_rad*180/pi,
                       'arc_center_overrun_m':actual_overrun,'exit_advance_m':self.exit_advance_m,
                       'straight_entry_offset_m':self.straight_entry_offset_m,
                       'odometry_pose_m_rad':self.odometry_pose,'svg_reference_pose_m_rad':reference,
                       'odometry_position_error_m':[self.odometry_pose[i]-reference[i] for i in range(2)],
                       'reacquire_good_frames':self.reacquire_good_frames,
                       'completed_segments':list(self.completed_segments),
                       'actual_velocity':self.actual,'soft_fault_reason':soft,'hardware_fault_reason':None,
                       'stop_module':None,'stop_reason':None}
        if self.dynamic:
            self.status['dynamic_curve_entry'] = self.dynamic_entry_log
            if self.cfg.get('after_s02'):
                self.status['s02_left_support_frames'] = self.support_frames
                self.status['s02_heading_rad'] = path.geometry.heading_error_rad
                self.status['s02_path_curvature'] = path.geometry.curvature_estimate
            if self.cfg.get('after_s04'):
                self.status['s04_right_support_frames'] = self.support_frames
                self.status['s04_normal_observation'] = straight_evidence
            if entry_approach:
                self.status['dynamic_curve_entry_pending'] = {
                    'direction': self.dynamic_entry[0], 'advance_m': advance_m,
                    'target_advance_m': advance, 'heading_error_rad': entry_heading_error,
                    'raw_entry_yaw_pulses': raw_entry_yaw_pulses,
                    'effective_entry_yaw_pulses': effective_entry_yaw_pulses,
                    'confirmation_frame_id': self.dynamic_entry[3]}
        if segment.kind == 'ARC' and max(projected_overrun,actual_overrun) > self.cfg['arc_max_center_overrun_m']:
            return self.stop('arc_yaw_correction_distance_limit',soft=soft)
        reached = center_progress >= 1 if straight_segment else both_reached and yaw_complete
        search_limit = self.arc_search_limit(segment)
        exit_aligned = False
        if search_limit > 0 and center_progress >= ARC_VISION_EXIT_FRACTION:
            line_found,exit_aligned = self.arc_line_found(vision,path,now,frame,expected_width,marker_status)
            if exit_aligned or self.arc_search_rad > 0 and line_found:
                # The camera sees the exit straight. Finishing the remaining
                # encoder counts would turn the car off a line it is already on.
                reached = True
            elif reached and not line_found and self.arc_search_rad < search_limit:
                # Encoders cannot see tire slip: the counts can be complete while
                # the body is still turned outward and the line is out of view.
                # Keep turning along the same radius, a few degrees at a time.
                self.arc_search_rad = min(search_limit,self.arc_search_rad+ARC_SEARCH_STEP_RAD)
                return self.plan(vision,path,now,serial_state,encoder_sample=encoder_sample,telemetry_sample=telemetry_sample,
                                 marker_suspected=marker_suspected,frame=frame,expected_width=expected_width,
                                 marker_ready=marker_ready,marker_speed=marker_speed,marker_kick=marker_kick,marker_status=marker_status)
        if reached:
            if (exit_overshoot and self.wheel_started_at[1] is None and previous_counts is not None
                    and counts[1] > previous_counts[1] and self.actual[1] > 0):
                # Right duty briefly went to zero, but the outer wheel is
                # still rolling. Keep both wheels in the current drive phase.
                self.wheel_started_at[1] = self.wheel_started_at[0]
            self.completed_segments.append({'segment_index':self.index,'corner_id':segment.corner_id or None,
                                            'target_pulses':nominal_goal,'actual_pulses':travelled,
                                            's02_exit_overshoot_used':exit_overshoot,
                                            'yaw_rad':yaw})
            self.status['completed_segments'] = list(self.completed_segments)
            self.status['arc_fallback_state'] = 'VISION_REACQUIRE'
            if (segment.kind == 'ARC'
                    and len(self.segments) <= 2 and self.index+1 == len(self.segments)):
                # Project the remaining displacement onto the SVG exit tangent.
                x,y,heading = reference
                current_x,current_y,_ = self.odometry_pose
                remaining = (x-current_x)*-sin(heading)+(y-current_y)*cos(heading)
                limit = self.cfg['arc_exit_advance_max_m']
                tolerance = self.cfg['arc_exit_advance_tolerance_m']
                if tolerance < remaining <= limit and not marker_suspected:
                    pulses = min(round(remaining/self.mpp),int(limit/self.mpp))
                    self.exit_advance_m = pulses*self.mpp
                    self.segments = (*self.segments,Segment('EXIT_ADVANCE',self.exit_advance_m,direction=segment.direction))
                elif remaining > limit:
                    return self.stop('arc_exit_advance_distance_limit',soft=soft)
                elif remaining > tolerance and marker_suspected:
                    return self.stop('arc_exit_marker_suspected',soft=soft)
            if self.index+1 == len(self.segments):
                self.finished = True
                self.status.update(stop_reason='experimental_route_complete',stop_module='experimental_corner',target_velocity=[0.,0.])
                return AutonomousDecision('VISION_REACQUIRE',stop_reason='experimental_route_complete')
            if segment.kind == 'ARC' and self.segments[self.index+1].kind == 'STRAIGHT':
                endpoint = self.reference_pose(1.)
                x,y,heading = endpoint
                cx,cy,_ = self.odometry_pose
                remaining = (x-cx)*-sin(heading)+(y-cy)*cos(heading)
                limit = self.cfg['straight_entry_distance_correction_max_m']
                self.straight_entry_offset_m = max(-limit,min(limit,remaining))
                self.straight_heading_anchor = None
                if self.dynamic:
                    self.dynamic_exit_heading = (
                        heading-segment.direction*yaw_trim if self.dynamic_arc_heading is None else
                        self.dynamic_arc_heading+segment.direction*(pi-yaw_trim))
                    if self.arc_search_rad > 0 or exit_aligned:
                        # The camera, not the encoder, ended this arc. Do not
                        # steer back to the encoder heading.
                        self.dynamic_exit_heading = self.odometry_pose[2]
            self.index += 1
            self.line_memory = None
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
                if segment.kind == 'STRAIGHT' and self.straight_heading_anchor is not None:
                    anchor_counts,heading_error = self.straight_heading_anchor
                    changes = tuple(a-b for a,b in zip(crossing,anchor_counts))
                    if min(changes) >= 0 and sum(changes)*self.mpp/2 <= .30:
                        heading = -heading_error+(changes[1]-changes[0])*self.mpp/self.cfg['wheelbase_m']
                        self.entry_yaw_pulses = round(heading*self.cfg['wheelbase_m']/self.mpp)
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
                             marker_suspected=marker_suspected,frame=frame,expected_width=expected_width,
                             marker_ready=marker_ready,marker_speed=marker_speed,marker_kick=marker_kick,marker_status=marker_status)
        if not self.dry_run and not self.started_motion:
            self.started_motion = all(n > 0 for n in travelled)
            if not self.started_motion and now-self.started >= self.cfg['startup_progress_s']:
                return self.stop('encoder_startup_no_progress',hardware=True,soft=soft)
        is_arc = segment.kind == 'ARC'
        outside = 1 if segment.direction > 0 else 0
        inside = 1-outside
        late_region = (segment.kind == 'EXIT_ADVANCE' or
                       (is_arc and center_progress >= self.cfg['arc_vision_start']))
        late_curvature = None
        edge_alignment = False
        candidate,rejection,source = None,None,None
        if late_region:
            candidate,rejection = self.late_vision_curvature(vision,path,now,marker_suspected,frame,expected_width)
            if candidate is not None:
                source = 'LOOKAHEAD'
            elif self.dynamic and is_arc and center_progress >= .75:
                exit_line = self.straight_observation(vision,path,now,frame,expected_width)
                if exit_line is not None:
                    candidate,_,_ = exit_line
                    limit = self.cfg['arc_vision_max_curvature']
                    candidate = max(-limit,min(limit,candidate))
                    source,rejection = 'EXIT_NORMAL_ROWS',None
        if candidate is None and is_arc:
            candidate = self.edge_curvature(vision,path,now,marker_suspected,frame,expected_width,segment.direction)
            if candidate is not None:
                source,rejection = ('LEFT_EDGE' if segment.direction > 0 else 'RIGHT_EDGE'),None
        if late_region or is_arc:
            self.late_vision_rejection = rejection
            frame_id = path.command.frame_id
            if candidate is None:
                self.late_vision_frames = 0
            elif frame_id != self.late_vision_frame_id:
                self.late_vision_frames = (self.late_vision_frames+1 if source == self.late_vision_source else 1)
            self.late_vision_frame_id = frame_id
            self.late_vision_source = source
            confirmations = 2 if source in ('LEFT_EDGE','RIGHT_EDGE') else self.cfg['arc_vision_confirm_frames']
            if candidate is not None and self.late_vision_frames >= confirmations:
                late_curvature = candidate
                edge_alignment = source in ('LEFT_EDGE','RIGHT_EDGE')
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
        arc_exit = (is_arc
                      and center_progress >= self.cfg['arc_exit_slow_start'])
        if arc_exit:
            fraction = min(1.,(center_progress-self.cfg['arc_exit_slow_start']) /
                           (1.-self.cfg['arc_exit_slow_start']))
            speed += fraction*(self.cfg['arc_exit_mps']-speed)
        if segment.kind == 'ARC':
            state = ('ARC_EDGE_ALIGN' if edge_alignment else 'ARC_VISION_ALIGN') if late_curvature is not None else ('ARC_FOLLOW' if soft is None else 'ARC_FALLBACK')
            if late_curvature is not None:
                speed = min(speed,self.cfg['arc_exit_mps'])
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
            route_distance = sum(travelled)*self.mpp/2
            if not self.dynamic:
                route_distance -= self.straight_entry_offset_m
            current_marker_support = (straight_evidence is not None or soft is None
                                      or bool(marker_status and marker_status.get('visible_bars')))
            observed_marker, marker_error = self.observed_marker_policy(marker_status,route_distance,now,
                                                                        current_support=current_marker_support)
            if marker_error:
                return self.stop(marker_error,soft=soft)
            state,speed,reason = self.straight_policy(segment,route_distance,soft if straight_evidence is None else None,
                                                      observed_marker=observed_marker)
            speed = max(speed,self.cfg['straight_min_mps'])
            if reason:
                return self.stop(reason,soft=soft)
            if self.dynamic_exit_heading is not None and not self.reacquiring:
                self.dynamic_exit_heading = None
        straight_alignment = False
        straight_alignment_source = None
        if entry_approach:
            # Keep the orientation at the confirmed curve approach until the axle
            # has advanced to the calibrated handover point. Encoder feedback
            # corrects yaw; do not steer toward the visible arc prematurely.
            state = 'DYNAMIC_CURVE_APPROACH'
            speed = min(speed,self.cfg['straight_alignment_mps'])
            if advance-advance_m <= self.cfg.get('curve_entry_slow_remaining_m',.02):
                speed = min(speed,self.cfg['reacquire_mps'])
            candidate = -2*sin(entry_heading_error)/self.cfg['exit_advance_alignment_lookahead_m']
            straight_alignment = True
            straight_alignment_source = 'ENCODER_ENTRY_HEADING'
        elif (segment.kind == 'STRAIGHT' and not self.arc_entry_window_active) or (marker_speed is not None and segment.kind == 'APPROACH'):
            if straight_evidence is not None:
                candidate,lateral,heading = straight_evidence
                if segment.kind == 'STRAIGHT':
                    self.straight_heading_anchor = (counts,heading)
                    self.remember_line(lateral,heading)
                straight_alignment = True
                straight_alignment_source = 'NORMAL_ROWS'
            else:
                candidate,rejection = self.late_vision_curvature(vision,path,now,marker_suspected,frame,expected_width)
                straight_alignment = candidate is not None
                straight_alignment_source = 'VISION' if straight_alignment else None
                lateral = path.lookahead.right if straight_alignment else 0.
                heading = (path.geometry.heading_error_rad or 0.) if straight_alignment else 0.
                if not straight_alignment and self.dynamic and segment.kind == 'STRAIGHT':
                    end_cluster = bool(marker_status and marker_status.get('end_cluster') is True)
                    remembered = self.remembered_line(end_cluster)
                    if remembered is not None:
                        candidate,lateral,heading = remembered
                        straight_alignment,straight_alignment_source = True,'LINE_MEMORY'
            if straight_alignment:
                state = 'STRAIGHT_VISION_ALIGN'
                if abs(lateral) >= self.cfg['straight_alignment_offset_m'] or abs(heading) >= .10:
                    speed = min(speed,self.cfg['straight_alignment_mps'])
        exit_heading_error = None
        if self.dynamic and self.dynamic_exit_heading is not None and self.reacquiring and not entry_approach:
            speed = min(speed,self.cfg['straight_alignment_mps'])
        if (self.dynamic and segment.kind == 'STRAIGHT' and self.dynamic_exit_heading is not None
                and self.reacquiring and not entry_approach and not straight_alignment):
            # The completed arc supplies a bounded tangent heading. Correct the
            # measured yaw while searching within the existing recovery distance.
            # Visual line evidence takes precedence whenever available.
            delta = self.dynamic_exit_heading-self.odometry_pose[2]
            exit_heading_error = atan2(sin(delta),cos(delta))
            candidate = 2*sin(exit_heading_error)/self.cfg['exit_advance_alignment_lookahead_m']
            limit = self.cfg['exit_advance_alignment_max_curvature']
            candidate = max(-limit,min(limit,candidate))
            straight_alignment = True
            straight_alignment_source = 'ENCODER_EXIT_HEADING'
            speed = min(speed,self.cfg['reacquire_mps'])
        if marker_speed is not None and straight_segment and not entry_approach:
            speed = min(speed,marker_speed) if exit_heading_error is not None else min(self.cfg['cruise_mps'],marker_speed)
        correction = 0.0
        if straight_alignment:
            limit = self.cfg['straight_alignment_max_curvature']
            correction = max(-limit,min(limit,candidate))
        elif soft is None and late_curvature is None:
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
        boost, yaw_deficit, exit_boost = (self.arc_steering_boost(segment,travelled,nominal_goal,
                                                                reference_curvature=reference_curvature)
                                         if segment.kind == 'ARC' else (0.,0.,0.))
        if segment.kind == 'ARC' and late_curvature is not None:
            correction = late_curvature-reference_curvature
            boost = exit_boost = 0.
        curvature = reference_curvature+correction+segment.direction*boost
        targets = [speed*(1+side*curvature*track/2) for side in (-1,1)]
        # Equal fractional arc progress limits drift even as wheel speeds differ.
        skew = (progress[1]-progress[0])*segment.length_m*self.cfg['progress_gain']
        limit = self.cfg['max_progress_correction_mps']
        skew = max(-limit,min(limit,skew)) if segment.kind != 'EXIT_ADVANCE' and late_curvature is None and not straight_alignment else 0.
        targets = [max(0.,targets[0]+skew),max(0.,targets[1]-skew)]
        for i in range(2):
            if not straight_segment and travelled[i] >= goal[i]:
                targets[i] = 0.
        terminal_creep = (arc_exit and track != self.cfg['wheelbase_m'] and segment.direction*yaw_error_pulses > 0
                          and targets[outside] > 0 and targets[inside] == 0)
        if terminal_creep:
            # Keep the inner wheel rolling under load rather than asking the
            # outer wheel to drag the stationary tire during the final turn.
            targets[inside] = min(self.cfg['arc_terminal_inner_mps'],targets[outside]/3)
        for i in range(2):
            if not self.dry_run and targets[i] > 0 and now-self.last_progress[i] >= self.cfg['stall_s']:
                return self.stop('left_stall' if i == 0 else 'right_stall',hardware=True,soft=soft)
        kick_pwm,kick_s = marker_kick if marker_kick is not None and straight_segment else (None,None)
        duty = self.motor_duty(targets,dt,now,allow_kick=not (arc_exit or segment.kind == 'EXIT_ADVANCE'),
                               kick_pwm=kick_pwm,kick_s=kick_s)
        pwm_trim = [0,0]
        yaw_pwm = 0
        straight_yaw_pwm = 0
        if not (straight_alignment and segment.kind == 'STRAIGHT'):
            self.yaw_shortfall,self.yaw_shortfall_pose = 0.,None
        inside_trim = 0
        inside_yaw_trim = 0
        outside_yaw_trim = 0
        late_yaw_trim = 0
        if boost and any(duty) and not terminal_creep:
            fraction = boost/self.cfg['arc_max_boost_curvature']
            outside = 1 if segment.direction > 0 else 0
            inside = 1-outside
            pwm_trim[outside] = round(self.cfg['arc_outer_pwm_boost']*fraction)
            pwm_trim[inside] = -round(self.cfg['arc_inner_pwm_trim']*fraction)
            yaw_pwm = round(min(self.cfg['arc_yaw_pwm_max'],
                                self.cfg['arc_yaw_pwm_gain']*max(0.,yaw_deficit)))
            pwm_trim[outside] += yaw_pwm
            pwm_trim[inside] -= yaw_pwm
        elif straight_alignment:
            yaw_pwm = round(-self.cfg['straight_alignment_pwm_max']*correction/self.cfg['straight_alignment_max_curvature'])
            pwm_trim = [yaw_pwm,-yaw_pwm]
            if self.dynamic and segment.kind == 'STRAIGHT':
                # Positive shortfall means more left yaw, hence more right duty.
                straight_yaw_pwm = self.straight_yaw_trim(correction,dt)
                outer = 1 if straight_yaw_pwm > 0 else 0
                extra = abs(straight_yaw_pwm)
                pwm_trim[outer] += extra
                if now-self.last_progress[1-outer] < 1.:
                    pwm_trim[1-outer] -= extra//2
        elif segment.kind == 'EXIT_ADVANCE':
            yaw_pwm = round(-self.cfg['exit_advance_alignment_pwm_max']*correction /
                            self.cfg['exit_advance_alignment_max_curvature'])
            pwm_trim = [yaw_pwm,-yaw_pwm]
        elif segment.kind == 'APPROACH':
            heading_error = travelled[1]-travelled[0]
            limit = self.cfg['approach_heading_pwm_max']
            yaw_pwm = round(max(-limit,min(limit,self.cfg['approach_heading_pwm_gain']*heading_error)))
            pwm_trim = [yaw_pwm,-yaw_pwm]
        if is_arc and targets[inside] > 0 and late_curvature is None and not terminal_creep:
            distance = sum(travelled)*self.mpp/2
            entry_fraction = max(0.,1.-distance/self.cfg['arc_entry_boost_distance_m'])
            overspeed = max(0.,self.actual[inside]-targets[inside])
            entry_trim = self.cfg['arc_entry_inner_trim']*entry_fraction
            speed_trim = min(self.cfg['arc_inner_overspeed_max'],
                             self.cfg['arc_inner_overspeed_gain']*overspeed)
            # Reduce inside-wheel drive while turning too slowly or entering the arc.
            if yaw_deficit > 0 or entry_fraction > 0:
                inside_yaw_trim = round(min(self.cfg['arc_yaw_trim_max'],
                                           self.cfg['arc_yaw_trim_gain']*max(0.,yaw_deficit)))
                inside_trim = round(entry_trim+speed_trim)+inside_yaw_trim
                pwm_trim[inside] -= inside_trim
        if is_arc and targets[outside] > 0 and targets[inside] > 0 and late_curvature is None and not terminal_creep:
            # Balance the yaw correction across both wheels to avoid adding cruise duty.
            # Keep terminal single-wheel correction separate.
            outside_yaw_trim = round(min(self.cfg['arc_outer_yaw_max'],
                                        self.cfg['arc_outer_yaw_gain']*max(0.,yaw_deficit)))
            if center_progress >= self.cfg['arc_late_yaw_start']:
                fraction = min(1.,(center_progress-self.cfg['arc_late_yaw_start'])/.15)
                late_yaw_trim = round(fraction*min(self.cfg['arc_late_yaw_max'],
                                                   self.cfg['arc_late_yaw_gain']*max(0.,yaw_deficit)))
            differential_trim = outside_yaw_trim+late_yaw_trim
            pwm_trim[outside] += differential_trim
            pwm_trim[inside] -= differential_trim
        if edge_alignment and targets[0] > 0 and targets[1] > 0 and not terminal_creep:
            edge_trim = round(self.cfg['arc_edge_pwm_max']*min(1.,max(0.,(abs(late_curvature)-4.)/4.)))
            pwm_trim[outside] += edge_trim
            pwm_trim[inside] -= edge_trim
        pwm_trim = [trim if phase == 'FEEDBACK' else 0 for trim,phase in zip(pwm_trim,self.startup_phase)]
        duty = tuple(max(0,min(255,value+trim)) if value else 0 for value,trim in zip(duty,pwm_trim))
        if (self.dynamic and is_arc and segment.direction < 0 and self.late_vision_source in ('LOOKAHEAD','EXIT_NORMAL_ROWS')
                and late_curvature is not None and min(targets) > 0 and max(duty)-min(duty) > ARC_VISION_PWM_DIFFERENCE):
            # The line is well inside the image. A nearly locked inner wheel
            # swings the car across it; edge recovery keeps its full authority.
            excess = max(duty)-min(duty)-ARC_VISION_PWM_DIFFERENCE
            duty = tuple(value-excess//2 if value == max(duty) else value+(excess-excess//2) for value in duty)
        terminal_pwm_floor = [0,0]
        straight_stall_assist = [0,0]
        if (segment.kind == 'STRAIGHT' or marker_speed is not None) and self.curves is not None:
            for i in range(2):
                if targets[i] > 0 and self.actual[i] < targets[i] and now-self.last_progress[i] >= self.cfg['straight_stall_assist_s']:
                    stalled_s = now-self.last_progress[i]
                    # A wheel that ignores the first assist needs more torque.
                    # Step it up well before the stall_s stop; the first new
                    # encoder pulse removes the assist.
                    steps = int((stalled_s-self.cfg['straight_stall_assist_s'])/self.cfg['straight_stall_step_s'])
                    assist = min(self.cfg['straight_stall_assist_max_pwm'],
                                 self.cfg['straight_stall_assist_pwm']+steps*self.cfg['straight_stall_step_pwm'])
                    if straight_alignment and pwm_trim[i] <= -3 and stalled_s < 1.:
                        # This is the inner wheel of a steering correction. A full
                        # assist would turn the car away from the line, so keep
                        # the commanded difference to the other wheel.
                        assist = min(assist,duty[1-i]+pwm_trim[i]-pwm_trim[1-i])
                    straight_stall_assist[i] = assist
            # A 300 ms encoder gap can be normal at low approach speed: one
            # 10.2 mm pulse takes about 360 ms at 0.028 m/s. Use this threshold
            # only to assist PWM; the independent stall_s guard remains the
            # hard stop if a wheel truly stops making progress.
            duty = tuple(max(value,assist) for value,assist in zip(duty,straight_stall_assist))
        if terminal_creep and self.curves is not None:
            # The calibration map starts at the lowest measured loaded speed.
            # Below that duty the interpolated setpoint may not move a tire.
            terminal_pwm_floor = [points[0][0] if target > 0 and actual < target else 0
                                  for points,target,actual in zip(self.curves,targets,self.actual)]
            duty = tuple(max(value,floor) for value,floor in zip(duty,terminal_pwm_floor))
        self.status.update(arc_fallback_state=state,target_velocity=targets,pwm=duty,vision_correction_curvature=correction,
                           arc_steering_boost_per_m=boost,arc_progress_yaw_error_deg=yaw_deficit*180/pi,
                           arc_exit_boost_per_m=exit_boost,
                           arc_pwm_trim=pwm_trim,arc_yaw_pwm_adjustment=yaw_pwm,
                           arc_direction=segment.direction,arc_inside_trim=inside_trim,arc_yaw_trim=inside_yaw_trim,
                           arc_outside_yaw_pwm=outside_yaw_trim,arc_late_yaw_pwm=late_yaw_trim,
                           arc_exit_slow=arc_exit,arc_terminal_creep=terminal_creep,terminal_pwm_floor=terminal_pwm_floor,
                           right_arc_inner_trim=inside_trim if segment.direction < 0 else 0,right_arc_yaw_trim=inside_yaw_trim if segment.direction < 0 else 0,
                           right_arc_outer_yaw_pwm=outside_yaw_trim if segment.direction < 0 else 0,right_arc_paired_inner_yaw_pwm=-outside_yaw_trim if segment.direction < 0 else 0,
                           right_arc_late_yaw_pwm=late_yaw_trim if segment.direction < 0 else 0,
                           right_arc_exit_slow=arc_exit and segment.direction < 0,right_arc_terminal_creep=terminal_creep and segment.direction < 0,exit_alignment_source=exit_alignment_source,
                           late_vision_confirmed=late_curvature is not None,late_vision_frames=self.late_vision_frames,
                           late_vision_rejection=self.late_vision_rejection,late_vision_curvature=late_curvature,
                           late_vision_source=self.late_vision_source,
                           exit_lateral_error_m=exit_lateral,exit_alignment_curvature=correction if exit_lateral is not None else None,
                           straight_alignment=straight_alignment,straight_alignment_source=straight_alignment_source,
                           dynamic_exit_heading_error_rad=exit_heading_error,
                           straight_stall_assist=straight_stall_assist,straight_yaw_pwm=straight_yaw_pwm,
                           reacquire_good_frames=self.reacquire_good_frames,expected_marker_window=self.marker_window_active,
                           expected_arc_entry_window=self.arc_entry_window_active,
                           wheel_startup_phase=list(self.startup_phase),
                           reacquire_start_m=self.reacquire_start_m)
        return AutonomousDecision(state,duty,raw_pwm=duty,pwm_mapping_mode='ENCODER_VELOCITY_EXPERIMENTAL')
