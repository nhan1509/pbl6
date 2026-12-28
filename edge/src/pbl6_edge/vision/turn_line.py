"""Find the guide line while the car turns.

The tracker expects a nearly upright line and hides rows with bars. After END the
camera looks back over three bars, so a turn needs its own small detector.
"""
from math import atan, cos, degrees, radians

import cv2
import numpy as np

SCALE = 4
WINDOW_M = .062         # Dark length along the line; also fits the line end at START.
FLANK_M = .022          # Just outside the 30 mm line, inside an 80 mm bar.
WIDTH_M = (.020, .042)  # A row of the bare line; bar rows are wider.
MAX_DEG = 33
STEP_DEG = 3
MAX_LEAN_DEG = 5        # Left over after the coarse search; more means a wrong strip.
MIN_ROWS = 9


def find_line(frame, sx, sy, near=None):
    """Return (None, meters right of the image center, left-positive heading rad) or None."""
    dark_views = _search(frame,sx,sy,near)
    if dark_views is None:
        return None
    candidates, mat, size = dark_views
    # Bars close together also form slanted strips. Only the real line is upright,
    # of line width and with white mat on both sides in its own rotated picture.
    best = None
    for turned, matrix, valid, column, angle in candidates:
        view = _refine(turned,cv2.warpAffine(mat,matrix,(size,size),flags=cv2.INTER_LINEAR),valid,column,angle,sx)
        if view is not None and (best is None or view[0] > best[0]):
            best = view
    return None if best is None else (None,*best[1:])


def _refine(turned, mat, valid, column, angle, sx):
    """Fit the bare line rows; the coarse angle only selects the right rows."""
    size, unit = turned.shape[0], SCALE*sx
    beside = max(2,round(.007/unit))
    x = int(round(column))
    dark, rows = turned > .5, np.arange(size)
    # First light pixel on each side of the column, for every row.
    left = x-np.argmin(dark[:,x::-1],axis=1)+1
    right = x+np.argmin(dark[:,x:],axis=1)-1
    width = (right-left+1)*unit
    bare = (dark[:,x]&(left > 1)&(right < size-2)&(width >= WIDTH_M[0])&(width <= WIDTH_M[1])
            &(valid[rows,np.clip(left-1,0,size-1)] > .5)&(valid[rows,np.clip(right+1,0,size-1)] > .5))
    clean = ((mat[rows,np.clip(left-beside,0,size-1)] > .5)&(mat[rows,np.clip(right+beside,0,size-1)] > .5))
    count = int(bare.sum())
    if count < MIN_ROWS or (bare&clean).sum() < .75*count:
        return None
    ys, xs = rows[bare].astype(float), (left[bare]+right[bare])/2
    if (ys[-1]-ys[0])*unit < .035:
        return None
    slope, offset = np.polyfit(ys,xs,1)
    keep = abs(xs-(slope*ys+offset)) <= 1.5
    if keep.sum() < max(MIN_ROWS,.75*count):
        return None
    slope, offset = np.polyfit(ys[keep],xs[keep],1)
    if abs(atan(float(slope))) > radians(MAX_LEAN_DEG):
        return None
    middle = size/2-.5
    # Upright picture: up is forward, so a left lean (x grows downwards) is a left heading.
    heading = radians(angle)+atan(float(slope))
    normal = (slope*middle+offset-middle)*cos(atan(float(slope)))
    return int(keep.sum()), float(normal*unit/cos(heading)), heading


def _search(frame, sx, sy, near):
    if frame is None or frame.ndim != 3:
        return None
    small = cv2.resize(frame,None,fx=1/SCALE,fy=1/SCALE,interpolation=cv2.INTER_AREA)
    high, low = small.max(axis=2), small.min(axis=2)
    dark = ((high <= 145)&((high-low) <= 50)).astype(np.float32)
    mat = ((low >= 105)&((high-low) <= 45)).astype(np.float32)
    if dark.mean() < .04:
        return None
    height, width = dark.shape
    size = int(np.hypot(height,width))+2
    center = (width/2-.5,height/2-.5)
    window, flank = max(3,round(WINDOW_M/(sy*SCALE))), round(FLANK_M/(sx*SCALE))
    core = max(3,round(.020/(sx*SCALE)))
    found = []
    seen = np.ones_like(dark)
    angles = np.arange(-MAX_DEG,MAX_DEG+.1,STEP_DEG)
    if near is not None:
        angles = angles[abs(angles-degrees(near)) <= 10]
    for angle in angles:
        # Turn the picture so that a line with this heading becomes upright.
        matrix = cv2.getRotationMatrix2D(center,-float(angle),1.)
        matrix[:,2] += (size/2-.5-center[0],size/2-.5-center[1])
        turned = cv2.warpAffine(dark,matrix,(size,size),flags=cv2.INTER_LINEAR)
        valid = cv2.warpAffine(seen,matrix,(size,size),flags=cv2.INTER_LINEAR)
        on = cv2.blur(turned,(core,window),borderType=cv2.BORDER_CONSTANT)
        sides = cv2.blur(turned,(3,window),borderType=cv2.BORDER_CONSTANT)
        inside = cv2.blur(valid,(3,window),borderType=cv2.BORDER_CONSTANT)
        c = slice(flank,size-flank)
        left, right = sides[:,:size-2*flank], sides[:,2*flank:]
        # The picture border may hide one side here; _refine needs both edges.
        left_in, right_in = inside[:,:size-2*flank] >= .6, inside[:,2*flank:] >= .6
        good = (on[:,c] >= .93)&(inside[:,c] >= .97)&(left <= .72)&(right <= .72)&(left_in|right_in)
        if not good.any():
            continue
        score = np.where(good,2*on[:,c]-np.where(left_in,left,.72)-np.where(right_in,right,.72),-1.)
        value = float(score.max())
        columns = np.nonzero(score >= value-.02)[1]
        found.append((turned,matrix,valid,float(np.median(columns))+flank,float(angle)))
    if not found:
        return None
    return found, mat, size


BAR_SCALE = 3
BAR_DEPTH_M = (.018, .042)
BAR_PITCH_M = (.052, .078)


def _bar_pairs(turned, light, unit):
    """Return (column, first bar center, second bar center) for every column crossing two bars."""
    columns = np.arange(0,turned.shape[1],2)
    dark = turned[:,columns].T
    edges = np.diff(dark.astype(np.int8),axis=1,prepend=0,append=0)
    c0, starts = np.nonzero(edges == 1)
    c1, ends = np.nonzero(edges == -1)
    size = turned.shape[0]
    depth = (ends-starts)*unit
    good = (starts > 3)&(ends < size-4)&(depth >= BAR_DEPTH_M[0])&(depth <= BAR_DEPTH_M[1])
    c0, starts, ends = c0[good], starts[good], ends[good]
    if len(c0) < 2:
        return np.empty((0,3))
    a, b, c, d = starts[:-1], ends[:-1], starts[1:], ends[1:]
    pitch = ((c+d)-(a+b))/2*unit
    keep = (c0[1:] == c0[:-1])&(pitch >= BAR_PITCH_M[0])&(pitch <= BAR_PITCH_M[1])
    if not keep.any():
        return np.empty((0,3))
    x, a, b, c, d = columns[c0[:-1][keep]], a[keep], b[keep], c[keep], d[keep]
    total = np.vstack((np.zeros((1,light.shape[1])),np.cumsum(light,axis=0)))
    between = (total[c-1,x]-total[b+1,x])/np.maximum(1,c-b-2)
    outside = (light[a-3,x]|light[a-2,x])&(light[d+1,x]|light[d+2,x])
    keep = (between >= .8)&outside
    return np.column_stack((x,(a+b)/2,(c+d)/2))[keep]


def _bar_middle(points, light, unit):
    """Return the middle column of 80 mm bars, also when the picture border cuts them."""
    left, right = points[:,0].min(), points[:,0].max()
    if (right-left)*unit > .045:
        return (left+right)/2
    size, step = light.shape[1], max(3,round(.008/unit))
    rows = np.clip(points[:,1:].mean(axis=0).round().astype(int),0,light.shape[0]-1)
    # Only the outer end of a bar has white mat beside it; the inner end meets the line.
    ends = [bool(light[rows,int(np.clip(x,0,size-1))].all()) for x in (left-step,right+step)]
    if ends == [False,True]:
        return right-.039/unit
    if ends == [True,False]:
        return left+.039/unit
    return (left+right)/2


def find_cluster(frame, sx, sy, near=None):
    """Return ('CLUSTER', meters right of the image center, left-positive heading rad) or None.

    Two or three equal bars 65 mm apart give the direction even when the line
    between them is at the picture border. The offset is that of the visible bars.
    """
    if frame is None or frame.ndim != 3:
        return None
    small = cv2.resize(frame,None,fx=1/BAR_SCALE,fy=1/BAR_SCALE,interpolation=cv2.INTER_AREA)
    high, low = small.max(axis=2), small.min(axis=2)
    dark = ((high <= 145)&((high-low) <= 50)).astype(np.float32)
    if dark.mean() < .03:
        return None
    mat = ((low >= 105)&((high-low) <= 45)).astype(np.float32)
    height, width = dark.shape
    unit, size = sx*BAR_SCALE, int(np.hypot(height,width))+2
    best = None
    angles = list(range(-MAX_DEG,MAX_DEG+1,6)) if near is None else [degrees(near)+d for d in (-9,-3,3,9)]
    refine = 1
    while angles or (best is not None and refine):
        if angles:
            angle = angles.pop()
        else:
            # Look again with the bars level: more columns show both bars in full.
            refine -= 1
            angle, best = degrees(best[2]), (0,*best[1:])
        matrix = cv2.getRotationMatrix2D((width/2-.5,height/2-.5),-float(angle),1.)
        matrix[:,2] += ((size-width)/2,(size-height)/2)
        turned = cv2.warpAffine(dark,matrix,(size,size),flags=cv2.INTER_LINEAR) > .5
        light = cv2.warpAffine(mat,matrix,(size,size),flags=cv2.INTER_LINEAR) > .5
        points = _bar_pairs(turned,light,unit)
        if len(points)*2*unit < .012:
            continue
        # Use one pair of bars: the one that most columns agree on.
        middle = points[(abs(points[:,1][:,None]-points[:,1])*unit <= .02).sum(axis=1).argmax(),1]
        points = points[abs(points[:,1]-middle)*unit <= .02]
        span = (points[:,0].max()-points[:,0].min()+1)*unit
        if len(points)*2*unit < .012 or not .012 <= span <= .095:
            continue
        slopes, rest = [], 0.
        first, second = np.triu_indices(len(points),1)
        run = points[second,0]-points[first,0]
        first, second, run = first[run > 2], second[run > 2], run[run > 2]
        for i in (1,2):
            # Median of the pairwise slopes: a rounded bar corner cannot tilt the result.
            slope = float(np.median((points[:,i][second]-points[:,i][first])/run))
            slopes.append(slope)
            level = points[:,i]-slope*points[:,0]
            rest = max(rest,float(np.quantile(abs(level-np.median(level)),.8)))
        # Both bars must be straight and parallel.
        if rest*unit > .006 or abs(slopes[0]-slopes[1]) > .20:
            continue
        lean = atan(float(np.mean(slopes)))
        if abs(lean) > radians(7) or (best is not None and len(points) <= best[0]):
            continue
        across = (_bar_middle(points,light,unit)-(size/2-.5))*unit
        # Bars that rise to the right (smaller row) belong to a line leaning left.
        heading = radians(angle)-lean
        best = (len(points),across/cos(heading),heading)
    return None if best is None else ('CLUSTER',*best[1:])


def find_direction(frame, sx, sy, near=None, *, line=True, offset=False, bars=True):
    """Prefer the bars; otherwise use the bare line.

    `near` is the heading seen in the previous picture. It keeps the search short:
    the Raspberry Pi must send a wheel command at least every 0.19 s. `line=False`
    skips the slower line search; `offset=True` measures the line beside the bars.
    """
    cluster = find_cluster(frame,sx,sy,near) if bars else None
    if cluster is None:
        return find_line(frame,sx,sy,near) if line else None
    if offset:
        bare = find_line(frame,sx,sy,cluster[2])
        if bare is not None and abs(bare[2]-cluster[2]) < radians(7):
            return 'CLUSTER', bare[1], cluster[2]
    return cluster
