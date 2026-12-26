#!/usr/bin/env python3
"""Local, silent video tracking and pen replay. Never infers contact or text."""
import argparse
import csv
import json
import math
from fractions import Fraction
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

STATES = {'contact', 'lift', 'missing'}
FIELDS = ['pts', 'x', 'y', 'state', 'page_x', 'page_y', 'stroke', 'confidence']


def probe_exact(path):
    command = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_frames',
               '-show_streams', '-show_entries',
               'stream=time_base:frame=best_effort_timestamp,duration,pkt_duration',
               '-of', 'json', str(path)]
    info = json.loads(subprocess.check_output(command))
    base = Fraction(info['streams'][0]['time_base'])
    frames = info['frames']
    pts = [int(f['best_effort_timestamp'])*base for f in frames]
    if not pts or any(b <= a for a, b in zip(pts, pts[1:])):
        raise ValueError('Video must have strictly increasing presentation timestamps')
    raw_tail = frames[-1].get('duration', frames[-1].get('pkt_duration', 0))
    tail = int(raw_tail)*base
    provenance = 'measured_frame_duration'
    if tail <= 0:
        tail = pts[-1]-pts[-2] if len(pts) > 1 else Fraction(1,30)
        provenance = 'inferred_previous_interval' if len(pts) > 1 else 'inferred_single_frame_1_30'
    return pts, tail, provenance, base


def probe(path):
    pts, tail, _, _ = probe_exact(path)
    return list(map(float, pts)), float(tail)


def protect_inputs(outputs, inputs):
    protected = {Path(p).resolve() for p in inputs}
    if any(Path(p).resolve() in protected or any(
            Path(p).exists() and source.exists() and Path(p).samefile(source)
            for source in protected) for p in outputs):
        raise ValueError('Output aliases a supplied input; choose a separate output path')


def number(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('Coordinates and timestamps must be finite')
    return result


def read_track(path):
    rows = []
    with open(path, newline='') as source:
        reader = csv.DictReader(source)
        if not {'pts', 'x', 'y', 'state'}.issubset(reader.fieldnames or []):
            raise ValueError('CSV requires pts,x,y,state columns')
        for line, row in enumerate(reader, 2):
            try:
                item = {'pts': number(row['pts']), 'state': row['state'], 'stroke': row.get('stroke', '') or ''}
                if item['state'] not in STATES:
                    raise ValueError('state must be contact, lift, or missing')
                for key in ('x', 'y', 'page_x', 'page_y', 'confidence'):
                    value = row.get(key, '')
                    item[key] = number(value) if value not in ('', None) else None
                if (item['x'] is None) != (item['y'] is None):
                    raise ValueError('x and y must be a pair')
                if item['state'] != 'missing' and item['x'] is None:
                    raise ValueError('contact/lift requires source coordinates')
                if (item['page_x'] is None) != (item['page_y'] is None):
                    raise ValueError('page_x and page_y must be a pair')
                if rows and item['pts'] <= rows[-1]['pts']:
                    raise ValueError('timestamps must strictly increase')
                rows.append(item)
            except (ValueError, TypeError) as error:
                raise ValueError(f'CSV line {line}: {error}') from error
    if not rows:
        raise ValueError('Track is empty')
    return rows


def write_track(path, rows):
    with open(path, 'w', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def contact_at(pts, windows):
    return any(a - 1e-6 <= pts <= b + 1e-6 for a, b in windows)


def load_windows(path):
    windows = json.loads(Path(path).read_text())
    if not isinstance(windows, list):
        raise ValueError('Contact windows must be a JSON list of [start,end] pairs')
    normalized = []
    for pair in windows:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError('Contact window must be [start,end]')
        a, b = map(number, pair)
        if b < a:
            raise ValueError('Contact end precedes start')
        if normalized and a <= normalized[-1][1]:
            raise ValueError('Contact windows must be ordered and non-overlapping')
        normalized.append([a, b])
    return normalized


def track(args):
    protect_inputs([args.output], [args.video, args.contacts])
    if args.template_radius < 1 or args.search_radius < 1 or not 0 <= args.threshold <= 1:
        raise ValueError('Positive template/search radii and threshold in [0,1] required')
    if not math.isfinite(args.color_tolerance) or args.color_tolerance <= 0 or args.min_area < 1:
        raise ValueError('Positive color tolerance and minimum area required')
    if args.color and any(v < 0 or v > 255 for v in args.color):
        raise ValueError('RGB channels must be in [0,255]')
    pts, _ = probe(args.video)
    windows = load_windows(args.contacts)
    for a, b in windows:
        if not any(a-1e-6 <= t <= b+1e-6 for t in pts):
            raise ValueError(f'Contact window [{a}, {b}] matches no source frame PTS')
    cap = cv2.VideoCapture(str(args.video))
    rows, template, last = [], None, args.seed
    for t in pts:
        ok, frame = cap.read()
        if not ok:
            raise ValueError('Decoder returned fewer frames than ffprobe')
        point, confidence = None, 0.0
        if args.color:
            rgb = np.array(args.color, dtype=float)
            distance = np.linalg.norm(frame[:, :, ::-1].astype(float) - rgb, axis=2)
            mask = (distance <= args.color_tolerance).astype('uint8')
            count, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
            if count > 1:
                idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                if stats[idx, cv2.CC_STAT_AREA] >= args.min_area:
                    point, confidence = centers[idx], 1.0
        else:
            if template is None:
                x, y = map(int, last)
                r = args.template_radius
                if x-r < 0 or y-r < 0 or x+r >= frame.shape[1] or y+r >= frame.shape[0]:
                    raise ValueError('Seed template falls outside frame')
                template = frame[y-r:y+r+1, x-r:x+r+1].copy()
            x, y = map(int, last)
            s, r = args.search_radius, args.template_radius
            left, top = max(0, x-s-r), max(0, y-s-r)
            right, bottom = min(frame.shape[1], x+s+r+1), min(frame.shape[0], y+s+r+1)
            region = frame[top:bottom, left:right]
            if region.shape[0] >= template.shape[0] and region.shape[1] >= template.shape[1]:
                result = cv2.matchTemplate(region, template, cv2.TM_SQDIFF_NORMED)
                error, _, location, _ = cv2.minMaxLoc(result)
                confidence = max(0.0, 1.0-error)
                if confidence >= args.threshold:
                    point = (left+location[0]+r, top+location[1]+r)
                    last = point
        state = 'missing' if point is None else ('contact' if contact_at(t, windows) else 'lift')
        rows.append(dict(pts=t, x=None if point is None else float(point[0]),
                         y=None if point is None else float(point[1]), state=state,
                         page_x=None, page_y=None, stroke=next((f'window-{i+1}' for i,(a,b) in enumerate(windows)
                             if a-1e-6 <= t <= b+1e-6), ''), confidence=confidence))
    cap.release()
    write_track(args.output, rows)


def aligned(rows, pts):
    if len(rows) != len(pts) or any(abs(row['pts']-t) > 1e-5 for row, t in zip(rows, pts)):
        raise ValueError('Track must have one row per source frame, matching actual ffprobe PTS (tolerance 10 us)')


def page_point(row, affine):
    if row['state'] == 'missing':
        return None
    if row['page_x'] is not None:
        return (row['page_x'], row['page_y'])
    a, b, c, d, e, f = affine
    return (a*row['x'] + b*row['y'] + c, d*row['x'] + e*row['y'] + f)


def ink_event(canvas, previous, row, point, map_point, width):
    """Each event is applied only when its actual source timestamp is reached."""
    if row['state'] != 'contact' or point is None:
        return None
    current = map_point(point)
    if not (0 <= current[0] < canvas.shape[1] and 0 <= current[1] < canvas.shape[0]):
        return None  # An out-of-bounds interval is a gap, not a cross-panel stroke.
    if previous is not None and previous[1] == row['stroke']:
        cv2.line(canvas, previous[0], current, (24, 35, 49), width, cv2.LINE_AA)
    cv2.circle(canvas, current, max(1, width//2), (24, 35, 49), -1, cv2.LINE_AA)
    return current, row['stroke']


def render(args):
    rows = read_track(args.track)
    exact_pts, exact_tail, tail_provenance, time_base = probe_exact(args.video)
    pts, tail = list(map(float, exact_pts)), float(exact_tail)
    aligned(rows, pts)
    output = Path(args.output)
    artifacts = [output/name for name in ('replay.mp4','clean.png','track.csv','timeline.csv','metadata.json')]
    protect_inputs(artifacts, [args.video, args.track])
    if not math.isfinite(args.fps) or args.fps <= 0 or args.fps > 240:
        raise ValueError('Output FPS must be in (0,240]')
    if args.ink_width < 1 or args.ink_width > 32:
        raise ValueError('Ink width must be in [1,32]')
    if not all(math.isfinite(v) for v in args.affine + (args.page_bounds or [])):
        raise ValueError('Spatial calibration must be finite')
    if any(row['page_x'] is not None for row in rows) and any(
            row['state'] != 'missing' and row['page_x'] is None for row in rows):
        raise ValueError('Provide page coordinates for all non-missing rows, or none')
    cap = cv2.VideoCapture(str(args.video))
    ok, frame = cap.read()
    if not ok:
        raise ValueError('Cannot decode source')
    height, width = frame.shape[:2]
    points = [page_point(row, args.affine) for row in rows]
    known = [p for p in points if p is not None]
    if args.page_bounds:
        xmin, ymin, xmax, ymax = args.page_bounds
    elif any(row['page_x'] is not None for row in rows):
        xmin, ymin = np.min(known, axis=0) if known else (0, 0)
        xmax, ymax = np.max(known, axis=0) if known else (1, 1)
        if xmax == xmin:
            xmin, xmax = xmin-.5, xmax+.5
        if ymax == ymin:
            ymin, ymax = ymin-.5, ymax+.5
    else:
        xmin, ymin, xmax, ymax = 0, 0, width, height
    if xmax <= xmin or ymax <= ymin:
        raise ValueError('Page bounds must have positive width and height')
    side, body, top, foot = 640, 480, 76, 48
    scale = min((side-64)/(xmax-xmin), (body-64)/(ymax-ymin))
    ox = (side-(xmax-xmin)*scale)/2
    oy = (body-(ymax-ymin)*scale)/2
    def mapped(p):
        return (round(ox+(p[0]-xmin)*scale), round(oy+(p[1]-ymin)*scale))
    ink = np.full((body, side, 3), 255, dtype=np.uint8)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    command = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', f'{side*2}x{top+body+foot}', '-r', str(args.fps), '-i', '-',
               '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(output/'replay.mp4')]
    encoder = subprocess.Popen(command, stdin=subprocess.PIPE)
    manifest = []
    index, applied, previous = 0, -1, None
    rate = Fraction(str(args.fps))
    total = max(1, math.ceil((exact_pts[-1]-exact_pts[0]+exact_tail)*rate),
                math.ceil((exact_pts[-1]-exact_pts[0])*rate)+1)
    try:
        for tick in range(total):
            elapsed = float(Fraction(tick)/rate)
            source_clock = exact_pts[0]+Fraction(tick)/rate
            while index+1 < len(pts) and exact_pts[index+1] <= source_clock:
                ok, frame = cap.read()
                if not ok:
                    raise ValueError('Source decode ended early')
                index += 1
            while applied < index:
                applied += 1
                previous = ink_event(ink, previous, rows[applied], points[applied], mapped, args.ink_width)
            row = rows[index]
            source = frame[:, :, ::-1].copy()
            if row['state'] != 'missing' and row['x'] is not None:
                center = (round(row['x']), round(row['y']))
                if 0 <= center[0] < width and 0 <= center[1] < height:
                    cv2.circle(source, center, 10, (0, 0, 0), 4, cv2.LINE_AA)
                    cv2.circle(source, center, 10, (255, 211, 56), 2, cv2.LINE_AA)
            ratio = min(side/width, body/height)
            resized = cv2.resize(source, (round(width*ratio), round(height*ratio)))
            board = np.full((top+body+foot, side*2, 3), (240, 243, 247), np.uint8)
            left, up = (side-resized.shape[1])//2, top+(body-resized.shape[0])//2
            board[up:up+resized.shape[0], left:left+resized.shape[1]] = resized
            board[top:top+body, side:] = ink
            if points[index] is not None:
                px, py = mapped(points[index])
                # Draw in a panel-local view so clipping cannot touch source footage.
                if 0 <= px < side and 0 <= py < body:
                    cv2.circle(board[top:top+body, side:], (px, py), 8, (215, 52, 100), 2, cv2.LINE_AA)
            image = Image.fromarray(board)
            draw = ImageDraw.Draw(image)
            try:
                font = ImageFont.truetype('DejaVuSans.ttf', 20)
                small = ImageFont.truetype('DejaVuSans.ttf', 16)
            except OSError:
                font = ImageFont.load_default(size=20)
                small = ImageFont.load_default(size=16)
            draw.text((24, 13), 'ORIGINAL FOOTAGE', fill='#182331', font=font)
            draw.text((side+24, 13), 'ACCUMULATING PEN MARKS', fill='#182331', font=font)
            draw.text((24, 44), f'Elapsed {elapsed:07.3f}s  |  source PTS {pts[index]:.6f}s', fill='#46566b', font=small)
            draw.text((side+24, 44), f'{row["state"].upper()}  |  contact labels: manual', fill='#46566b', font=small)
            draw.text((24, top+body+14), 'Yellow: source proxy   Pink: registered position   Missing/lift: no ink', fill='#46566b', font=small)
            encoder.stdin.write(image.tobytes())
            manifest.append({'tick': tick, 'elapsed': elapsed, 'source_pts': pts[index], 'state': row['state']})
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise ValueError('ffmpeg encoding failed')
    finally:
        cap.release()
        if encoder.poll() is None:
            encoder.kill()
            encoder.wait()
    Image.fromarray(ink).save(output/'clean.png')
    write_track(output/'track.csv', rows)
    with open(output/'timeline.csv', 'w', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=['tick', 'elapsed', 'source_pts', 'state'])
        writer.writeheader()
        writer.writerows(manifest)
    (output/'metadata.json').write_text(json.dumps({'schema_version': 1, 'output_fps': args.fps,
        'source_time_base': str(time_base), 'source_tail_exact': str(exact_tail), 'tail_duration_provenance': tail_provenance,
        'source_start_pts': pts[0], 'source_last_pts': pts[-1], 'source_tail_seconds': tail,
        'page_bounds': [float(v) for v in (xmin,ymin,xmax,ymax)], 'affine': args.affine,
        'timing': 'preceding source frame; no future marks; silent CFR output'}, indent=2)+'\n')


def demo(args):
    root = Path(args.output)
    root.mkdir(parents=True, exist_ok=True)
    clip = root/'synthetic.mkv'
    encoder = subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24',
        '-s','320x240','-r','20','-i','-','-an','-c:v','ffv1',str(clip)], stdin=subprocess.PIPE)
    truth = []
    for i in range(80):
        t = i/20
        x, y = round(45+220*i/79), round(120+60*math.sin(i/12))
        frame = np.full((240,320,3), 246, np.uint8)
        cv2.rectangle(frame,(16,16),(303,223),(210,215,220),1)
        if i not in (45,46,47):
            cv2.line(frame,(x-18,y-36),(x,y),(75,80,85),5)
            cv2.circle(frame,(x,y),5,(30,120,245),-1)
        encoder.stdin.write(frame.tobytes())
        truth.append({'pts':t,'x':x,'y':y})
    encoder.stdin.close()
    if encoder.wait():
        raise ValueError('Synthetic encoding failed')
    (root/'contacts.json').write_text(json.dumps([[.25,1.2],[1.75,1.75],[2,3.8]]))
    (root/'truth.json').write_text(json.dumps(truth))
    tracking = argparse.Namespace(video=clip, contacts=root/'contacts.json', output=root/'track.csv',
        color=[30,120,245], color_tolerance=25, min_area=8, seed=None,
        template_radius=8, search_radius=35, threshold=.8)
    track(tracking)
    rendering = argparse.Namespace(video=clip, track=root/'track.csv', output=root/'render', fps=30,
        affine=[1,0,0,0,1,0], page_bounds=None, ink_width=3)
    render(rendering)
    print(f'Synthetic exercise written to {root}')


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    sub = result.add_subparsers(dest='command', required=True)
    tracking = sub.add_parser('track', help='Track a marker or seeded template; contact labels are manual')
    tracking.add_argument('video', type=Path)
    tracking.add_argument('--contacts', type=Path, required=True)
    tracking.add_argument('--output', type=Path, required=True)
    mode = tracking.add_mutually_exclusive_group(required=True)
    mode.add_argument('--color', type=int, nargs=3, metavar=('R','G','B'))
    mode.add_argument('--seed', type=float, nargs=2, metavar=('X','Y'))
    tracking.add_argument('--color-tolerance', type=float, default=45)
    tracking.add_argument('--min-area', type=int, default=8)
    tracking.add_argument('--template-radius', type=int, default=8)
    tracking.add_argument('--search-radius', type=int, default=35)
    tracking.add_argument('--threshold', type=float, default=.85)
    tracking.set_defaults(func=track)
    rendering = sub.add_parser('render', help='Render original footage beside cumulative marks')
    rendering.add_argument('video', type=Path)
    rendering.add_argument('--track', type=Path, required=True)
    rendering.add_argument('--output', type=Path, required=True)
    rendering.add_argument('--fps', type=float, default=30)
    rendering.add_argument('--affine', type=float, nargs=6, default=[1,0,0,0,1,0])
    rendering.add_argument('--page-bounds', type=float, nargs=4, metavar=('XMIN','YMIN','XMAX','YMAX'))
    rendering.add_argument('--ink-width', type=int, default=3)
    rendering.set_defaults(func=render)
    exercise = sub.add_parser('demo', help='Generate, track and render a deterministic vector-only clip')
    exercise.add_argument('--output', type=Path, default=Path('demo-output'))
    exercise.set_defaults(func=demo)
    return result


def main():
    args = parser().parse_args()
    try:
        args.func(args)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
