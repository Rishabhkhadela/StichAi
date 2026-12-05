"""Deterministic millimeter polyline operations."""
from __future__ import annotations
import hashlib, json, math
from typing import Iterable, Sequence
Point = tuple[float, float]
Polyline = tuple[Point, ...]

def clean_polyline(points: Iterable[Sequence[float]], *, closed=False) -> Polyline:
    out=[]
    for raw in points:
        if len(raw)!=2 or isinstance(raw[0],bool) or isinstance(raw[1],bool): raise ValueError("points must be numeric coordinate pairs")
        p=(float(raw[0]),float(raw[1]))
        if not all(math.isfinite(v) for v in p): raise ValueError("coordinates must be finite")
        if not out or p!=out[-1]: out.append(p)
    if closed and len(out)>1 and out[-1]==out[0]: out.pop()
    need=3 if closed else 2
    if len(out)<need or (closed and len(set(out))<3): raise ValueError("path has too few distinct points")
    if path_length(out,closed=closed)<=0: raise ValueError("path length must be positive")
    return tuple(out)

def segment_lengths(points: Sequence[Point], *, closed=False):
    pairs=list(zip(points,points[1:]))
    if closed and len(points)>1: pairs.append((points[-1],points[0]))
    return tuple(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in pairs)

def path_length(points: Sequence[Point], *, closed=False): return math.fsum(segment_lengths(points,closed=closed))

def cumulative_lengths(points: Sequence[Point], *, closed=False):
    out=[0.0]
    for d in segment_lengths(points,closed=closed): out.append(out[-1]+d)
    return tuple(out)

def interpolate_at(points: Sequence[Point], distance: float, *, closed=False) -> Point:
    if not math.isfinite(distance): raise ValueError("distance must be finite")
    lens=segment_lengths(points,closed=closed); total=math.fsum(lens)
    if not lens or total<=0: raise ValueError("cannot interpolate a degenerate path")
    distance=distance%total if closed else min(total,max(0.0,distance))
    walked=0.0
    for i,d in enumerate(lens):
        if distance<=walked+d or i==len(lens)-1:
            a,b=points[i],points[(i+1)%len(points)]; t=0.0 if d==0 else (distance-walked)/d
            return a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
        walked+=d
    return points[0]

def corner_indices(points: Sequence[Point], *, closed=False, minimum_turn_degrees=45.0):
    if not math.isfinite(minimum_turn_degrees) or not 0<=minimum_turn_degrees<=180: raise ValueError("corner threshold must be in 0..180")
    ids=range(len(points)) if closed else range(1,len(points)-1); out=[]
    for i in ids:
        p,c,n=points[(i-1)%len(points)],points[i],points[(i+1)%len(points)]
        u=(c[0]-p[0],c[1]-p[1]); v=(n[0]-c[0],n[1]-c[1]); den=math.hypot(*u)*math.hypot(*v)
        if den:
            angle=math.degrees(math.acos(max(-1.0,min(1.0,(u[0]*v[0]+u[1]*v[1])/den))))
            if angle+1e-12>=minimum_turn_degrees: out.append(i)
    return tuple(out)

def reverse_polyline(points: Sequence[Point], *, closed=False):
    return (points[0],*reversed(points[1:])) if closed else tuple(reversed(points))

def _count(length,target,minimum,maximum):
    lo=max(1,math.ceil(length/maximum-1e-12)); hi=math.floor(length/minimum+1e-12) if minimum else math.inf
    preferred=max(1,int(math.floor(length/target+0.5)))
    return max(lo,min(int(hi),preferred)) if lo<=hi else lo

def resample_polyline(points: Iterable[Sequence[float]], *, target_length_mm, minimum_length_mm,
                      maximum_length_mm, closed=False, preserve_corners=True, corner_threshold_degrees=45.0):
    """Uniform continuous arc-length samples between exact corner anchors."""
    vals=(target_length_mm,minimum_length_mm,maximum_length_mm)
    if any(not math.isfinite(x) for x in vals) or target_length_mm<=0 or minimum_length_mm<0 or maximum_length_mm<=0 or minimum_length_mm>maximum_length_mm:
        raise ValueError("invalid stitch length constraints")
    src=clean_polyline(points,closed=closed); cum=cumulative_lengths(src,closed=closed); total=cum[-1]
    corners=corner_indices(src,closed=closed,minimum_turn_degrees=corner_threshold_degrees) if preserve_corners else ()
    anchors=sorted(set((0.0,total,*(cum[i] for i in corners if i))))
    out=[src[0]]
    for a,b in zip(anchors,anchors[1:]):
        count=_count(b-a,target_length_mm,minimum_length_mm,maximum_length_mm)
        for j in range(1,count+1):
            d=a+(b-a)*j/count
            p=src[0] if closed and math.isclose(d,total,abs_tol=1e-12) else interpolate_at(src,d,closed=closed)
            if p!=out[-1]: out.append(p)
    if closed and out[-1]==out[0]: out.pop()
    elif not closed:
        if math.dist(out[-1],src[-1])<=1e-9: out[-1]=src[-1]
        else: out.append(src[-1])
    return tuple(out)

def _rdp(points,tolerance):
    if len(points)<=2: return tuple(points)
    a,b=points[0],points[-1]; dx,dy=b[0]-a[0],b[1]-a[1]; den=dx*dx+dy*dy; ds=[]
    for p in points[1:-1]:
        if den==0: d=math.hypot(p[0]-a[0],p[1]-a[1])
        else:
            t=max(0.0,min(1.0,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)); d=math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)
        ds.append(d)
    if not ds or max(ds)<=tolerance: return (a,b)
    i=ds.index(max(ds))+1; l=_rdp(points[:i+1],tolerance); r=_rdp(points[i:],tolerance)
    return (*l[:-1],*r)

def simplify_polyline(points: Iterable[Sequence[float]], tolerance_mm, *, closed=False, preserve_corners=True, corner_threshold_degrees=45.0):
    if not math.isfinite(tolerance_mm) or tolerance_mm<0: raise ValueError("tolerance must be finite and non-negative")
    src=clean_polyline(points,closed=closed)
    if tolerance_mm==0:return src
    corners=corner_indices(src,closed=closed,minimum_turn_degrees=corner_threshold_degrees) if preserve_corners else ()
    if closed:
        start=min(corners) if corners else 0
        seq=tuple(src[(start+i)%len(src)] for i in range(len(src)))
        ring=(*seq,seq[0])
        if preserve_corners and corners:
            stops=sorted({0,len(seq),*((i-start)%len(src) for i in corners if i!=start)})
            out=[]
            for a,b in zip(stops,stops[1:]):
                part=_rdp(ring[a:b+1],tolerance_mm);out.extend(part if not out else part[1:])
        else:
            out=_rdp(ring,tolerance_mm)
        if out and out[-1]==out[0]:out=out[:-1]
        return tuple(out) if len(out)>=3 else src
    stops=sorted({0,len(src)-1,*corners}); out=[]
    for a,b in zip(stops,stops[1:]):
        part=_rdp(src[a:b+1],tolerance_mm); out.extend(part if not out else part[1:])
    return tuple(out)

def _densify(points):
    out=[]
    for a,b in zip(points,points[1:]):
        for i in range(4):
            t=i/4
            out.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t))
    out.append(points[-1])
    return out

def path_deviation_mm(source: Sequence[Point], generated: Sequence[Point], *, closed=False):
    """Shapely Hausdorff estimate, densified at quarter segments."""
    from shapely.geometry import LineString
    a,b=list(source),list(generated)
    if closed:a.append(a[0]);b.append(b[0])
    if len(a)<2 or len(b)<2:raise ValueError("deviation needs non-degenerate paths")
    # Shapely 1.x and 2.x compatible; explicit quarter-segment sampling approximates densification.
    return float(LineString(_densify(a)).hausdorff_distance(LineString(_densify(b))))

def path_bounds(points):
    if not points:raise ValueError("bounds require points")
    xs,ys=zip(*points);return min(xs),min(ys),max(xs),max(ys)

def point_polyline_distance_mm(point, points, *, closed=False):
    """Minimum Euclidean distance from one point to a polyline segment."""
    pairs=list(zip(points,points[1:]))
    if closed and len(points)>1:pairs.append((points[-1],points[0]))
    best=math.inf
    for a,b in pairs:
        dx,dy=b[0]-a[0],b[1]-a[1];den=dx*dx+dy*dy
        t=0.0 if den==0 else max(0.0,min(1.0,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/den))
        best=min(best,math.hypot(point[0]-a[0]-t*dx,point[1]-a[1]-t*dy))
    return best

def stable_path_id(points, *, closed, source_region_id, color_id, provenance):
    payload={"points":[[round(x,9),round(y,9)] for x,y in points],"closed":closed,"region":source_region_id,"color":color_id,"provenance":provenance}
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()[:16]
    return f"stitchpath-{digest}"
