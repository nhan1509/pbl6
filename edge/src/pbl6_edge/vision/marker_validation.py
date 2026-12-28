"""Camera-only transverse bar observations and encoder-indexed marker grouping."""
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import json

import cv2
import numpy as np


@dataclass(frozen=True)
class Bar:
    center_y: float
    center_x: float
    width_m: float
    depth_m: float
    leading_clear: bool = False


@dataclass(frozen=True)
class Observation:
    bars: tuple[Bar, ...]
    clear_line: bool
    clear_background: bool = False


def load_marker_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    if cfg["version"] != 1 or any(not isinstance(v, (int, float)) or isinstance(v, bool)
                                  or not isfinite(v) or v <= 0 for v in cfg.values()):
        raise ValueError("Invalid marker configuration")
    if not (cfg["line_width_m"] < cfg["bar_width_m"] and
            cfg["dedup_distance_m"] < (cfg["bar_depth_m"]+cfg["bar_gap_m"])/2 and
            cfg["min_confirm_frames"] >= 2 and
            .05 <= cfg["approach_mps"] <= .10 and .01 <= cfg["stop_tolerance_m"] <= .03
            and 185 <= cfg.get("startup_pwm",200) <= 210 and .1 <= cfg.get("startup_s",.2) <= .25):
        raise ValueError("Invalid marker geometry or confirmation")
    return cfg


def _clipped_rows(ys, lefts, rights, usable, width, sx, cfg, normal):
    """Bar rows cut by one image side, verified against the complete line nearby.

    The visible end must lie half a bar from the line center, and the hidden end
    must be expected outside the image. The line itself must be fully visible.
    """
    found = {}
    # Drop the corner rows of a slanted bar, whose center jumps between rows.
    normal = {y:x for y,x in normal.items()
              if any(abs(normal.get(y+d,1e9)-x) <= 1.5 for d in (-1,1))}
    if len(normal) < 5:
        return found
    rows = np.array(sorted(normal))
    centers = np.array([normal[int(y)] for y in rows])
    half = cfg["bar_width_m"]/(2*sx)
    tolerance = .010/sx
    touching = usable & ((lefts == 0) != (rights == width))
    for y,left,right in zip(ys[touching],lefts[touching],rights[touching]):
        near = np.abs(rows-y) <= 60
        if np.count_nonzero(near) < 5:
            continue
        # Extrapolate along the line so a slanted track is not mistaken for an offset bar.
        near_rows,near_centers = rows[near],centers[near]
        if near_rows[-1]-near_rows[0] >= 40:
            slope,offset = np.polyfit(near_rows,near_centers,1)
            center = slope*y+offset
        else:
            center = float(np.median(near_centers))
        cut_right = right == width
        visible_end = left if cut_right else right
        expected = center-half if cut_right else center+half
        hidden = center+half if cut_right else center-half
        outside = hidden >= width-1-tolerance if cut_right else hidden <= tolerance
        if abs(visible_end-expected) <= tolerance and outside:
            found[int(y)] = (float(center),cfg["bar_width_m"])
    return found


def observe_bars(frame, sx, sy, cfg):
    """Find complete, dark transverse bands connected to normal line evidence."""
    if (frame is None or frame.ndim != 3 or frame.shape[2] != 3 or
            not all(isfinite(v) and v > 0 for v in (sx,sy))):
        return Observation((),False)
    gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
    pixels = frame.astype(np.int16)
    high,low = pixels.max(axis=2),pixels.min(axis=2)
    mask[(high > 170) | (high-low > 60)] = 0
    # Close narrow reflections across the tape without bridging successive bars.
    close_width = cfg.get("marker_close_width_px", 5)
    if type(close_width) is not int or not 1 <= close_width <= 31 or close_width % 2 == 0:
        raise ValueError("Invalid marker closing width")
    mask = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((1,close_width),np.uint8))
    height,width = mask.shape
    wide,normal = {},{}
    padded = np.pad(mask>0,((0,0),(1,1)),constant_values=False)
    edge_y,edge_x = np.nonzero(padded[:,1:] != padded[:,:-1])
    ys,lefts,rights = edge_y[::2],edge_x[::2],edge_x[1::2]
    widths = (rights-lefts)*sx
    long = widths >= .018
    unique = np.bincount(ys[long],minlength=height)[ys] == 1
    accept = long & unique & (lefts>0) & (rights<width)
    for y,left,right,w in zip(ys[accept],lefts[accept],rights[accept],widths[accept]):
        center = (left+right-1)/2
        if abs(w-cfg["bar_width_m"]) <= cfg["width_tolerance_m"]:
            wide[int(y)] = (center,w)
        elif abs(w-cfg["line_width_m"]) <= .012:
            normal[int(y)] = center
    clipped = _clipped_rows(ys,lefts,rights,long&unique,width,sx,cfg,normal)
    wide.update(clipped)
    groups = []
    for y in sorted(wide):
        if not groups or y-groups[-1][-1] > 3:
            groups.append([])
        groups[-1].append(y)
    bars = []
    for rows in groups:
        first,last = rows[0],rows[-1]
        depth = (last-first+1)*sy
        if (first < 2 or last >= height-2 or abs(depth-cfg["bar_depth_m"]) > cfg["depth_tolerance_m"]
                or len(rows)/(last-first+1) < .8):
            continue
        cx = float(np.median([wide[y][0] for y in rows]))
        neighbors = [x for y,x in normal.items() if 0 < first-y <= 30 or 0 < y-last <= 30]
        if len(neighbors) < 5 or abs(float(np.median(neighbors))-cx)*sx > .025:
            continue
        center_y = (first+last)/2
        # The previous bar would lie below this one in the image when moving forward.
        spacing = cfg["bar_depth_m"]+cfg["bar_gap_m"]
        previous_center = center_y+spacing/sy
        lo = round(previous_center-cfg["bar_depth_m"]/(2*sy))
        hi = round(previous_center+cfg["bar_depth_m"]/(2*sy))
        prior_line = (0 <= lo < hi < height and
                      sum(y in normal for y in range(lo,hi+1)) >= .70*(hi-lo+1))
        # START can begin at a terminal bar with blank background behind it.
        # The line always fills the gap between bars of one group, so a short
        # blank strip under the bar is enough. Ignore shadows beside the track.
        half = cfg["bar_width_m"]/(2*sx)
        tail = mask[last+4:,max(0,round(cx-half)):round(cx+half)+1]
        blank_behind = (tail.shape[0]*sy >= .012 and float(np.mean(tail>0)) < .025
                        and sum(0 < first-y <= 30 for y in normal) >= 5)
        bars.append(Bar(center_y,cx,float(np.median([wide[y][1] for y in rows])),depth,
                        bool(prior_line or blank_behind)))
    # A shadow of the car can widen a few line rows at the image bottom. Only
    # rows deep enough to be a bar, or a bar entering at the top, block clearance.
    blocked = any(rows[0] < 2 or (rows[-1]-rows[0]+1)*sy >= cfg["bar_depth_m"]*(.5 if rows[-1] >= height-2 else .25)
                  for rows in groups)
    clear = len(normal) >= .70*height and not blocked and (max(normal.values())-min(normal.values()))*sx < .04
    background = not blocked and float(np.mean((high <= 100)&((high-low) <= 50))) < .05 and float(np.median(gray)) > 110
    return Observation(tuple(bars),bool(clear),bool(background))


@dataclass
class _PendingBar:
    position: float
    frames: int
    last_frame: int


class MarkerSequence:
    """Merge observations of physical bars and commit a cluster only after it is passed."""
    def __init__(self,cfg,*,allow_secondary_single_frame=False):
        self.cfg = cfg
        self.allow_secondary_single_frame = allow_secondary_single_frame
        self.pending = []
        self.previous_s = None
        self.previous_frame = None
        self.clear_frames = 0
        self.closed_count = 0
        self.rejected = 0
        self.last_committed = None
        self.ready = False

    def reset(self):
        if self.pending:
            self.rejected += 1
        self.pending.clear()
        self.clear_frames = 0
        self.closed_count = 0
        self.ready = False

    def end_cluster(self):
        """Three evenly spaced bars were seen; only END has three."""
        if len(self.pending) != 3 or self.closed_count not in (0,3):
            return False
        spacing = self.cfg["bar_depth_m"]+self.cfg["bar_gap_m"]
        return (max(p.frames for p in self.pending) >= self.cfg["min_confirm_frames"]
                and all(abs(b.position-a.position-spacing) <= self.cfg["spacing_tolerance_m"]
                        for a,b in zip(self.pending,self.pending[1:])))

    def update(self,frame_id,distance_m,observation,height,sy,*,entry_evidence=False):
        if self.previous_frame is not None and frame_id <= self.previous_frame:
            return None
        if not isfinite(distance_m):
            self.reset()
            return None
        if self.previous_s is not None and not 0 <= distance_m-self.previous_s <= self.cfg["max_frame_distance_m"]:
            self.reset()
        self.previous_s,self.previous_frame = distance_m,frame_id
        if not self.ready:
            first_bar = max(observation.bars,key=lambda b:b.center_y,default=None)
            self.ready = (observation.clear_line or (first_bar is not None and first_bar.leading_clear)
                          or (entry_evidence and not observation.bars))
            if not self.ready:
                return None
        k = self.cfg.get("perspective_per_px", 0.)
        center_y = height / 2 if k else (height-1)/2
        def forward_at(row):
            dy = center_y - row
            return distance_m + self.cfg["camera_forward_m"] + dy*sy/(1+k*dy)

        spacing = self.cfg["bar_depth_m"]+self.cfg["bar_gap_m"]
        near_edge = forward_at(height-1)
        for bar in sorted(observation.bars,key=lambda b:-b.center_y):
            position = forward_at(bar.center_y)
            if self.last_committed is not None and position <= self.last_committed+self.cfg["dedup_distance_m"]:
                continue
            # Two physical bars are a full spacing apart. Anything within half of
            # that is the same bar, displaced by delayed encoder samples.
            match = min(self.pending,key=lambda p:abs(p.position-position),default=None)
            if match is not None and abs(match.position-position) > spacing/2:
                match = None
            if match is not None:
                if match.last_frame != frame_id:
                    match.position = (match.position*match.frames+position)/(match.frames+1)
                    match.frames += 1
                    match.last_frame = frame_id
            else:
                # A newly observed contiguous bar contradicts earlier clearance.
                if self.closed_count and position <= self.pending[self.closed_count-1].position+spacing+self.cfg["spacing_tolerance_m"]:
                    self.closed_count = 0
                if (not self.closed_count and self.pending and bar.leading_clear
                        and position > self.pending[-1].position+spacing+self.cfg["spacing_tolerance_m"]):
                    # The incoming bar itself verifies the expected preceding
                    # bar location is clear, even without an entirely clear image.
                    self.closed_count = len(self.pending)
                self.pending.append(_PendingBar(position,1,frame_id))
        self.pending.sort(key=lambda p:p.position)
        if (self.closed_count or len(self.pending))>3 or len(self.pending)-self.closed_count>3:
            self.reset()
            return None
        trailing_clear = observation.clear_line or (len(self.pending)==3 and observation.clear_background)
        self.clear_frames = self.clear_frames+1 if trailing_clear else 0
        if not self.pending:
            return None
        # Preserve observed clearance between physical groups while subsequent
        # bars enter the camera before the previous group can be committed.
        if not self.closed_count and self.clear_frames >= 2:
            self.closed_count = len(self.pending)
        # Pass the expected next bar position and enough clear line to exclude it.
        if not self.closed_count:
            return None
        cluster = self.pending[:self.closed_count]
        last = cluster[-1].position
        if near_edge < last+spacing+self.cfg["bar_depth_m"]/2:
            return None
        confirmed = all(p.frames >= self.cfg["min_confirm_frames"] for p in cluster)
        regular = all(abs((b.position-a.position)-spacing) <= self.cfg["spacing_tolerance_m"]
                      for a,b in zip(cluster,cluster[1:]))
        positions = [p.position for p in cluster]
        support_frames = [p.frames for p in cluster]
        # Mission mode permits a complete secondary bar observed once when a
        # separate bar has multi-frame support and all measured spacings agree.
        # Leading/trailing clearance and complete-bar geometry remain mandatory.
        relaxed = (self.allow_secondary_single_frame and len(positions) >= 2 and regular
                   and not confirmed and max(support_frames) >= self.cfg['min_confirm_frames'])
        self.last_committed = last
        del self.pending[:self.closed_count]
        self.closed_count = 0
        self.clear_frames = 0
        if not regular or (not confirmed and not relaxed):
            self.rejected += 1
            return {"event":"marker_rejected","bar_centers_m":positions,"reason":"support_or_spacing",
                    "bar_support_frames":support_frames,"support_confirmed":confirmed,"spacing_valid":regular,
                    "bar_spacing_m":[b-a for a,b in zip(positions,positions[1:])]}
        count = len(positions)
        return {"event":"marker_observed","kind":{1:"START",2:"STATION",3:"END"}[count],
                "count":count,"bar_centers_m":positions,"axle_distance_m":distance_m,
                "last_bar_relative_m":last-distance_m,"bar_support_frames":support_frames,
                "support_confirmed":confirmed,"spacing_valid":regular,
                "classification_quality":"RELAXED_SECONDARY_SUPPORT" if relaxed else "CONFIRMED"}


class LiveMarkerMonitor:
    """Associate camera observations with interpolated raw encoder samples."""
    def __init__(self,cfg,sx,sy,meters_per_pulse,*,allow_secondary_single_frame=False):
        self.cfg,self.sx,self.sy,self.mpp = cfg,sx,sy,meters_per_pulse
        self.allow_secondary_single_frame = allow_secondary_single_frame
        self.sequence = MarkerSequence(cfg,allow_secondary_single_frame=allow_secondary_single_frame)
        self.segment = None
        self.baseline = None
        self.previous = None
        self.previous_sample_time = None
        self.buffer = []
        self.event = None

    def acknowledge(self):
        """Release a delivered terminal event while retaining cluster history."""
        self.event = None

    def reset_tracking(self,reset_distance=False):
        self.sequence.reset()
        self.buffer.clear()
        self.previous = self.previous_sample_time = None
        if reset_distance:
            self.baseline = None

    def update(self,frame_id,frame,encoder_sample,now,segment,active,eligible,frame_timestamp=None,entry_evidence=False):
        if segment != self.segment or not active or not eligible:
            self.sequence = MarkerSequence(self.cfg,allow_secondary_single_frame=self.allow_secondary_single_frame)
            self.reset_tracking(reset_distance=True)
            self.event = None
            self.segment = segment
        if not eligible or frame is None:
            self.reset_tracking()
            return {"ready":False,"pending":False,"event":None}
        observation = observe_bars(frame,self.sx,self.sy,self.cfg)
        ready = bool(observation.clear_line or any(b.leading_clear for b in observation.bars))
        status = {"ready":ready,"pending":bool(observation.bars or self.sequence.pending),"event":None,
                  "visible_bars":len(observation.bars)}
        if not active:
            return status
        if self.event is not None:
            return dict(status,event=self.event)
        if encoder_sample is None or not 0 <= now-encoder_sample[0] <= self.cfg["max_encoder_age_ms"]/1000:
            self.reset_tracking()
            return status
        timestamp,encoder = encoder_sample
        counts = (encoder.get("left_count"),encoder.get("right_count"))
        if any(type(c) is not int or c < 0 for c in counts):
            self.reset_tracking()
            return status
        frame_time = now if frame_timestamp is None else frame_timestamp
        if not isfinite(frame_time) or not 0 <= now-frame_time <= .25:
            self.reset_tracking()
            return status
        if self.previous is not None and (any(a<b for a,b in zip(counts,self.previous))
                                          or timestamp < self.previous_sample_time):
            self.sequence = MarkerSequence(self.cfg,allow_secondary_single_frame=self.allow_secondary_single_frame)
            self.reset_tracking(reset_distance=True)
        if self.baseline is None:
            self.baseline = counts
        if self.previous is None:
            self.previous = counts
            self.previous_sample_time = timestamp
        distance = sum(a-b for a,b in zip(counts,self.baseline))*self.mpp/2
        self.buffer.append((frame_id,frame_time,observation,frame.shape[0],entry_evidence))
        if len(self.buffer) > 20:
            self.reset_tracking()
            return status
        previous_distance = sum(a-b for a,b in zip(self.previous,self.baseline))*self.mpp/2
        sample_dt = timestamp-self.previous_sample_time
        if sample_dt > .35 or distance-previous_distance > .075:
            self.reset_tracking()
            return status
        event = None
        remaining = []
        for item in self.buffer:
            fid,stamp,obs,height,entry_support = item
            if stamp > timestamp:
                remaining.append(item)
                continue
            fraction = min(1.,max(0.,(stamp-self.previous_sample_time)/sample_dt)) if sample_dt>0 else 1.
            frame_distance = previous_distance+(distance-previous_distance)*fraction
            observed = self.sequence.update(fid,frame_distance,obs,height,self.sy,entry_evidence=entry_support)
            if observed is not None:
                event = observed
                event["frame_id"] = fid
                event["frame_timestamp"] = stamp
                event["encoder_counts"] = list(counts)
                if event["event"] == "marker_observed":
                    event["observation_axle_distance_m"] = event["axle_distance_m"]
                    event["axle_distance_m"] = distance
                    event["last_bar_relative_m"] = event["bar_centers_m"][-1]-distance
                    if event["kind"] != "START":
                        self.event = event
                        break
        self.buffer = remaining
        self.previous = counts
        self.previous_sample_time = timestamp
        return dict(status,pending=bool(self.sequence.pending or observation.bars),event=event,
                    distance_m=distance,sequence_ready=self.sequence.ready,sequence_rejected=self.sequence.rejected,
                    pending_bar_centers_m=[round(p.position,4) for p in self.sequence.pending],
                    pending_bar_support_frames=[p.frames for p in self.sequence.pending],
                    closed_bar_count=self.sequence.closed_count,end_cluster=self.sequence.end_cluster(),clear_frames=self.sequence.clear_frames,
                    confirmed_bar_count=sum(p.frames>=self.cfg["min_confirm_frames"] for p in self.sequence.pending))
