"""Optional spatial measurements. No contact inference or temporal interpolation.

Image axes are x right, y down. Shaft axis points from tip toward visible barrel.
Angles follow OpenCV's positive counterclockwise image rotation convention.
"""
import cv2
import numpy as np


def gray(image):
    data = np.asarray(image, dtype=np.float32)
    if data.ndim != 2 or min(data.shape) < 3 or not np.isfinite(data).all():
        raise ValueError('Expected a finite 2D grayscale image at least 3x3')
    return data


def vector(value):
    value = np.asarray(value, dtype=float)
    if value.shape != (2,) or not np.isfinite(value).all():
        raise ValueError('Expected a finite xy pair')
    return value


def unit(axis):
    axis = vector(axis)
    length = np.linalg.norm(axis)
    if length < 1e-9:
        raise ValueError('Shaft axis must be nonzero')
    return axis/length


def peak_delta(left, center, right):
    denominator = left-2*center+right
    return float(np.clip(.5*(left-right)/denominator, -.5, .5)) if denominator < -1e-9 else 0.


def locate(image, template, anchor, near, radius=24, angles=(-4, 0, 4), scales=(.98, 1, 1.02),
           axis=(0, -1), min_score=.8, min_std=2):
    """Return tip-anchor xy, rotated axis and score, or None for weak/flat evidence.

    anchor is template-local xy. near is predicted image xy for that anchor.
    Template must contain background margin around every tested transform.
    """
    image, template = gray(image), gray(template)
    anchor, near, axis = vector(anchor), vector(near), unit(axis)
    h, w = template.shape
    if not (0 <= near[0] < image.shape[1] and 0 <= near[1] < image.shape[0]):
        return None
    if not (0 <= anchor[0] < w and 0 <= anchor[1] < h) or not np.isfinite(radius) or radius < 1:
        raise ValueError('Anchor must be inside template and radius positive')
    if not -1 <= min_score <= 1 or not np.isfinite(min_std) or min_std <= 0:
        raise ValueError('Invalid score or contrast threshold')
    angles, scales = tuple(angles), tuple(scales)
    if not angles or not scales or not np.isfinite(angles+scales).all() or min(scales) <= 0:
        raise ValueError('Finite angles and positive scales required')
    if template.std() < min_std:
        return None
    left, top = np.maximum(0, np.floor(near-anchor-radius)).astype(int)
    right, bottom = np.minimum(image.shape[::-1], np.ceil(near-anchor+radius+(w,h))).astype(int)
    region = image[top:bottom, left:right]
    if region.shape[0] < h or region.shape[1] < w or region.std() < min_std:
        return None
    best = None
    for angle in angles:
        for scale in scales:
            matrix = cv2.getRotationMatrix2D(tuple(anchor), float(angle), float(scale))
            rotated = cv2.warpAffine(template, matrix, (w,h), borderValue=float(np.median(template)))
            if rotated.std() < min_std:
                continue
            scores = cv2.matchTemplate(region, rotated, cv2.TM_CCOEFF_NORMED)
            _, score, _, (x,y) = cv2.minMaxLoc(scores)
            if score < min_score or (best is not None and score <= best['score']):
                continue
            dx = peak_delta(*scores[y,x-1:x+2]) if 0 < x < scores.shape[1]-1 else 0
            dy = peak_delta(*scores[y-1:y+2,x]) if 0 < y < scores.shape[0]-1 else 0
            best = dict(xy=np.array([left+x+dx,top+y+dy])+anchor,
                        axis=unit(matrix[:,:2]@axis), score=float(score), angle=angle, scale=scale)
    return best


def contrast_profile(image, tip, axis, distances, flank=4):
    """Center minus mean flanks along lower shaft. None means out-of-frame."""
    image, tip, axis = gray(image), vector(tip), unit(axis)
    distances = np.asarray(distances,dtype=float)
    if distances.ndim != 1 or len(distances) < 3 or not np.isfinite(distances).all() or not np.isfinite(flank) or flank <= 0:
        raise ValueError('Finite 1D distances and positive flank required')
    return _profile(image, tip, axis, distances, flank)


def _profile(image, tip, axis, distances, flank):
    # Internal spatial sampler. Callers validate each image once per frame.
    normal = np.array([-axis[1],axis[0]])
    points = tip + distances[:,None]*axis + np.array([-flank,0,flank])[:,None,None]*normal
    if (points < 0).any() or (points[:,:,0] > image.shape[1]-1).any() or (points[:,:,1] > image.shape[0]-1).any():
        return None
    samples = cv2.remap(image,points[:,:,0].astype('float32'),points[:,:,1].astype('float32'),cv2.INTER_LINEAR)
    return samples[1]-(samples[0]+samples[2])/2


def refine_axis(image, tip, axis, distances, accepted_profiles, offsets=None, flank=4, max_error=400., diagnostics=None):
    """Choose axial shift minimizing MSE to the median of manually accepted profiles.

    Returned xy = tip + offset*axis. Rejected candidates return None.
    max_error is finite grayscale-intensity-squared MSE, calibrated on accepted data.
    Optional diagnostics dict records reason, error and offset even on rejection.
    Accepted profiles must use the same distances, flank and shaft scale.
    """
    report = {} if diagnostics is None else diagnostics
    report.update(reason='no_valid_profile', error=None, offset=None)
    if not np.isfinite(max_error) or max_error <= 0:
        raise ValueError('max_error must be finite and positive')
    image, tip, axis = gray(image), vector(tip), unit(axis)
    distances = np.asarray(distances,dtype=float)
    if distances.ndim != 1 or len(distances) < 3 or not np.isfinite(distances).all() or not np.isfinite(flank) or flank <= 0:
        raise ValueError('Finite 1D distances and positive flank required')
    profiles = np.asarray(accepted_profiles,dtype=float)
    if profiles.ndim != 2 or profiles.shape[0] < 1 or profiles.shape[1] != len(distances) or not np.isfinite(profiles).all():
        raise ValueError('Supply finite accepted profiles with matching lengths')
    reference = np.median(profiles,axis=0)
    if np.ptp(reference) < 1:
        report['reason'] = 'flat_reference'
        return None
    offsets = np.arange(-4,4.001,.1) if offsets is None else np.asarray(offsets,dtype=float)
    if offsets.ndim != 1 or len(offsets) < 3 or not np.isfinite(offsets).all() or not (np.diff(offsets) > 0).all():
        raise ValueError('Supply at least three strictly increasing finite offsets')
    best, usable_offsets = None, []
    for delta in offsets:
        profile = _profile(image,tip+delta*axis,axis,distances,flank)
        if profile is None or np.ptp(profile) < 1:
            continue
        usable_offsets.append(float(delta))
        error = float(np.mean((profile-reference)**2))
        if best is None or error < best['error']:
            best = dict(xy=tip+delta*axis,offset=float(delta),error=error,profile=profile)
    if best is None:
        return None
    report.update(error=best['error'], offset=best['offset'])
    if best['offset'] in (usable_offsets[0], usable_offsets[-1]):
        report['reason'] = 'boundary_optimum'
        return None
    if best['error'] > max_error:
        report['reason'] = 'max_error_exceeded'
        return None
    report['reason'] = 'accepted'
    return best


def register(point, corner, slope=0., scale=(1,1), shear=0., expansion=1., signs=(1,-1)):
    """Page u,v with explicit orientation. Default v increases upward in image.

    dy' = dy-slope*dx; v=expansion*dy'/sy; u=dx/sx-shear*v.
    Apply signs last. Facing-writer footage still needs independent orientation checks.
    """
    delta, scale, signs = vector(point)-vector(corner), vector(scale), vector(signs)
    if (scale <= 0).any() or not np.isfinite([slope,shear,expansion]).all() or expansion <= 0 or not np.isin(signs,[-1,1]).all():
        raise ValueError('Positive scales/expansion, finite calibration and signs +/-1 required')
    v = expansion*(delta[1]-slope*delta[0])/scale[1]
    return np.array([delta[0]/scale[0]-shear*v,v])*signs
