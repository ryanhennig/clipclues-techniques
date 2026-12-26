# Pen motion replay

**See the motion and its accumulated marks on the same clock.** The left panel holds original footage with a contrasting source marker. The right panel shows ink only after its labeled contact frame. A clean image and numeric evidence accompany every replay.

## Quick start

From the repository root, with Python 3.10+, FFmpeg and ffprobe installed.

```sh
python -m pip install -r techniques/pen-motion-replay/requirements.txt
python techniques/pen-motion-replay/replay.py demo --output demo-output
python -m unittest discover -s techniques/pen-motion-replay/tests -v
```

The deterministic exercise draws a vector pen and blue tip, inserts a single-frame contact and tracking occlusion, tracks the tip and renders it. Generated data belongs in your own workspace. Do not commit it to this catalog.

## Track a permitted clip

Work on a copy of the raw input, isolated from captions, references and reveals. Inspect the footage frame by frame and record manual contact windows as source timestamps. `contacts.json` is a list of inclusive `[start,end]` pairs. A pair with equal values is a single-frame dot when it matches a source PTS. An empty list marks all observed positions as lift. Windows must be ordered and non-overlapping, and each must match a source frame. Typos fail explicitly. Every window receives a unique stroke ID, so even contacts on adjacent frames remain separate.

```json
[[0.4, 1.2], [1.76, 1.76], [2.0, 2.6]]
```

A distinct colored tip or attached marker works best on a fixed camera.

```sh
python techniques/pen-motion-replay/replay.py track input.mp4 \
  --color 30 120 245 --color-tolerance 35 --contacts contacts.json --output track.csv
```

Alternatively, seed a visible tip/proxy in the first decoded frame using source pixel coordinates.

```sh
python techniques/pen-motion-replay/replay.py track input.mp4 \
  --seed 152 88 --template-radius 8 --search-radius 35 \
  --threshold 0.85 --contacts contacts.json --output track.csv
```

The template stays fixed to avoid silent drift. It searches near the last accepted position. Color tracking uses the largest connected matching region. Neither helper is a general hand/pen detector. Competing colors, rotation, deformation, occlusion and motion beyond the search radius require inspection, manual corrections, reseeding on a separate clip, or an independently supplied track. A confidence value measures matching. Contact and calibrated uncertainty require separate evidence. Do not bridge uncertain intervals to make a plausible word.

## Import or correct a track

The CSV uses these columns.

| Column | Meaning |
|---|---|
| `pts` | Original `ffprobe` `best_effort_timestamp_time`, seconds. Strictly increasing, one row for every source frame |
| `x`, `y` | Tip/proxy in decoded source pixels, origin upper left. Required for contact/lift, optional for missing |
| `state` | Exactly `contact`, `lift` or `missing`. Contact/lift are manual labels |
| `page_x`, `page_y` | Optional registered page coordinates, any consistent units. Supply both for every non-missing row or neither |
| `stroke` | Optional identifier. A change starts a new stroke even on consecutive contact frames |
| `confidence` | Optional numeric helper score. Retain uncertainty notes separately |

```csv
pts,x,y,state,page_x,page_y,stroke,confidence
0.000,121,82,lift,0.1,0.2,a,0.95
0.040,122,83,contact,0.12,0.21,a,0.96
0.160,,,missing,,,,
0.280,126,85,contact,0.16,0.23,b,0.91
```

Use actual source timestamps, including a nonzero start. Do not replace them with `frame/fps`. Obtain the frame list with the following command.

```sh
ffprobe -v error -select_streams v:0 -show_frames \
  -show_entries frame=best_effort_timestamp_time -of json input.mp4
```

Correct positions or labels directly in a copy of the CSV. Preserve the original track and document why each correction was made. For moving pages/cameras or a view facing the writer, register each frame into a common page plane and supply `page_x,page_y`. Source `x,y` still marks the visible tip/proxy. A single fixed affine transform cannot compensate for moving pages or projective perspective.

For a fixed camera, `--affine a b c d e f` maps `(x,y)` to `(a*x+b*y+c,d*x+e*y+f)`. It can rotate, reflect, scale, translate or shear. Use deliberate manual calibration, never rotate toward an expected answer. Page coordinates override affine mapping. Their bounds are uniformly fitted using all tracked positions (spatial framing only). Use explicit `--page-bounds xmin ymin xmax ymax` for independently calibrated, reproducible framing. Without page coordinates, default bounds are the source dimensions. Supply bounds when affine output extends beyond them.

```sh
python techniques/pen-motion-replay/replay.py render input.mp4 \
  --track corrected.csv --output replay-output --fps 30 \
  --page-bounds 0 0 1 1
```

Omit `--page-bounds` for source pixel coordinates or automatic fitting of page coordinates. A mirror correction in source pixel coordinates could use `--affine -1 0 319 0 1 0` for a 320-pixel-wide page. Perspective needs calibrated page coordinates from an external homography/registration step. The CLI does not guess them.

## Timing and artifacts

The tool reads exact integer source PTS multiplied by the stream rational time base with ffprobe and decodes frames in presentation order. It rejects missing/non-increasing timestamps, CSV mismatches over 10 microseconds, incomplete pairs and non-finite numbers. Ordinary finite strictly increasing VFR footage is supported. Exotic decoder disagreement or timestamp discontinuities require repair in a separate documented preprocessing step. Never silently replace timing.

Integer PTS and rational ticks are compared exactly internally.  CSV timestamps remain compatible with six-decimal ffprobe output. The silent MP4 has a configurable constant output tick (`1/--fps`, default 1/30 second). At elapsed `t` it displays the latest source frame whose PTS is at or before `first_pts+t`. No future frame or ink is selected. Each elapsed contact event is applied, including frames shorter than an output tick. Visible event delay is less than one output tick. Output duration rounds the source duration up to a tick, holding the final frame. If the last event falls after the last regular tick, an extra tick is included so final ink is visible. A missing last-frame duration falls back to the previous PTS interval (or 1/30 for a one-frame clip), recorded in metadata with measured-versus-inferred duration provenance. Original audio is intentionally excluded. This tool makes no audio sync claim.

| Artifact | Purpose |
|---|---|
| `replay.mp4` | Legible side-by-side footage and accumulating marks, elapsed time, displayed source PTS and state |
| `clean.png` | Final accumulated marks, no cursor or labels |
| `track.csv` | Validated per-source-frame positions and labels |
| `timeline.csv` | Every output tick mapped to the displayed source PTS and state |
| `metadata.json` | Timing convention, source PTS extent, output FPS, spatial bounds and affine matrix |

Consecutive contact frames connect only while their stroke identifier stays the same. Lift or missing always breaks the line. Every isolated contact draws a dot. The pink registered cursor also appears during lift. It is not ink. A proxy on the barrel is not the physical tip. Tilt or hidden contact can produce systematic errors that page registration alone cannot repair.

## Troubleshooting

If the marker disappears, inspect matching confidence and frames. Mark missing rather than extrapolating. If the path drifts with the paper, supply per-frame page registration. If output appears mirrored or upside down, check camera/page orientation independently of any interpretation. If CSV timing fails, regenerate the source frame list from the exact video used for rendering. FFmpeg must support `libx264`. Test the synthetic exercise in your environment first.

## Refine difficult motion before interpretation

The bundled trackers are starting points. For panning/sloping pages, use the subpixel tracking and page-registration recipe in the [agent instructions](INSTRUCTIONS.md), then import its CSV. Use contact cues as evidence for manual review and document ambiguity. Inspect pauses and dots. Never erase a short mark just because a minimum-length filter expects longer strokes. Smooth within each confirmed stroke only, preserving the raw data and timestamps.

Timing and motion clusters alone do not establish letters. A fixed hidden shaft-length assumption can create long diagonal travel as the pen tilts. Escalate tracking/calibration precision and report ambiguity before attempting interpretation. Out-of-bounds projected positions are treated as gaps. Cursors and ink cannot draw into the original-footage pane. The CLI rejects outputs that alias supplied video, contact data, or imported tracks. Choose a separate result directory.

## Regenerate the synthetic preview

From the repository root, generate the demo and convert its silent replay into an 800-pixel-wide looping GIF at 12 fps. FFmpeg creates and applies an adaptive palette in the same command.

```sh
python techniques/pen-motion-replay/replay.py demo --output demo-output
ffmpeg -v error -y -i demo-output/render/replay.mp4 -filter_complex '[0:v]fps=12,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a' -loop 0 techniques/pen-motion-replay/preview.gif
```

## Optional precision measurements

[`precision.py`](precision.py) is an agent-facing measurement module using the existing dependencies. It matches a bank of rotated/scaled gray templates around a user-specified tip anchor, refines the match peak quadratically and aligns lower-shaft contrast profiles to a median of manually accepted profiles. A profile is center intensity minus the mean of two lateral flanks. Axial refinement minimizes mean squared profile difference over candidate offsets. Every weak detection stays missing. There is no temporal interpolation or contact classifier.

Image coordinates increase right and down. The shaft axis points from the anchor toward the barrel. With a vertical shaft rising from its tip, use `(0,-1)`. Positive template angles follow OpenCV's counterclockwise convention. An axial offset moves the anchor along that rotated unit axis. The template needs background margin so tested rotations/scales do not clip its shaft. Exclude hidden-tip lengths from observed coordinates unless explicitly labeling them as hypotheses.

Supply a manually measured page corner, robust near-edge slope and scales for each frame. The module computes `dy_corrected=dy-slope*dx`, `v=expansion*dy_corrected/sy`, then `u=dx/sx-shear*v`, and applies orientation signs last. These parameters model local slope, scale, shear and vertical expansion. They do not estimate page landmarks or a projective camera automatically. Default signs `(1,-1)` make page v increase upward in the image. Verify facing-writer orientation independently and change signs when visible landmarks support it.

### Worked adapter

Run this example from a private workspace after pointing `technique_dir` at the checkout. The source, frame index, seed, crop and angle/scale ranges are placeholders. `page-calibration.csv` must have one aligned row per source PTS with measured `corner_x,corner_y,slope,sx,sy,shear,expansion` values. `contacts.json` contains manually reviewed contact windows. Choose `accepted_ids` before evaluation from visibly reliable frames. The reference seed belongs to `reference_index`, while `first_seed` independently initializes frame zero. Calibrate the normal and recovery radii and the allowed ROI. After loss, a wider search proposes candidates that remain missing until their frame IDs are explicitly reviewed and added to `reviewed_reacquisitions`. Inspect the candidate positions in `diagnostics.csv`, then rerun. No reacquired candidate is silently accepted. Inspect height, shadow and speed plots before assigning contacts.

```python
import csv
from pathlib import Path
import sys
import cv2
import numpy as np

technique_dir = Path("../clipclues-techniques/techniques/pen-motion-replay")
sys.path.insert(0, str(technique_dir))
import precision as p
import replay as r

source = Path("input.mp4")
reference_index = 0  # Any manually chosen source frame is supported.
seed = np.array([50., 55.])  # Anchor in the chosen reference frame.
first_seed = np.array([50., 55.])  # Independently measured anchor in frame zero.
normal_radius, recovery_radius = 24, 96  # Placeholder bounds to calibrate.
search_roi = (0, 0, 100, 100)  # Reviewed source-pixel region, replace for your clip.
reviewed_reacquisitions = set()  # Add only frame IDs whose candidates you reviewed.
max_profile_error = 100.  # Example intensity-squared MSE, calibrate before use.
left, top, right, bottom = 30, 10, 70, 70
accepted_ids = {reference_index}  # Add only independently inspected good frames.
pts, _ = r.probe(source)
if not 0 <= reference_index < len(pts):
    raise ValueError("Reference frame is outside the source")
cap = cv2.VideoCapture(str(source))
for _ in range(reference_index + 1):
    ok, reference = cap.read()
    if not ok:
        raise ValueError("Cannot decode reference frame")
cap.release()
reference = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
template = reference[top:bottom, left:right].copy()
anchor = seed - [left, top]
axis = np.array([0., -1.])
distances = np.linspace(-3, 25, 57)
initial = p.contrast_profile(reference, seed, axis, distances)
if initial is None or np.ptp(initial) < 1:
    raise ValueError("Choose a visible, structured lower-shaft reference")
accepted = [initial]
with open("page-calibration.csv", newline="") as file:
    calibration = list(csv.DictReader(file))
if len(calibration) != len(pts):
    raise ValueError("Page calibration must cover every source frame")
windows = r.load_windows("contacts.json")
for a, b in windows:
    if not any(a-1e-6 <= t <= b+1e-6 for t in pts):
        raise ValueError("A contact window matches no source frame")
cap = cv2.VideoCapture(str(source))
near, rows, diagnostics, lost = first_seed.copy(), [], [], False
for index, (timestamp, cal) in enumerate(zip(pts, calibration)):
    if abs(float(cal["pts"])-timestamp) > 1e-5:
        raise ValueError("Page calibration PTS mismatch")
    ok, frame = cap.read()
    if not ok:
        raise ValueError("Source decode ended early")
    image = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    x0, y0, x1, y1 = search_roi
    if not (0 <= x0 < x1 <= image.shape[1] and 0 <= y0 < y1 <= image.shape[0]):
        raise ValueError("Search ROI must be inside source frame")
    was_lost = lost
    match = p.locate(image[y0:y1, x0:x1], template, anchor, near-[x0,y0],
                     radius=recovery_radius if lost else normal_radius,
                     angles=(-4, -2, 0, 2, 4), scales=(.98, 1., 1.02), axis=axis)
    report = dict(pts=timestamp, reason="low_template_score", error=None, offset=None,
                  candidate_x=None, candidate_y=None, score=None, reacquisition=was_lost)
    if match is not None:
        match["xy"] += [x0,y0]
        report.update(candidate_x=float(match["xy"][0]), candidate_y=float(match["xy"][1]),
                      score=match["score"])
        if was_lost and index not in reviewed_reacquisitions:
            report["reason"] = "reacquisition_requires_review"
            match = None
    row = dict(pts=timestamp, x=None, y=None, state="missing",
               page_x=None, page_y=None, stroke="", confidence=None)
    lost = True  # Only an accepted measurement clears loss.
    if match is not None:
        # Normalize sampling geometry to the matched shaft scale.
        refined = p.refine_axis(image, match["xy"], match["axis"],
                                distances*match["scale"], accepted,
                                flank=4*match["scale"], max_error=max_profile_error,
                                diagnostics=report)
        if refined is not None:
            near = refined["xy"]
            lost = False
            page = p.register(near, (float(cal["corner_x"]), float(cal["corner_y"])),
                              slope=float(cal["slope"]),
                              scale=(float(cal["sx"]), float(cal["sy"])),
                              shear=float(cal["shear"]), expansion=float(cal["expansion"]),
                              signs=(1, -1))
            window = next((i for i, (a,b) in enumerate(windows)
                           if a-1e-6 <= timestamp <= b+1e-6), None)
            row.update(x=float(near[0]), y=float(near[1]),
                       page_x=float(page[0]), page_y=float(page[1]),
                       state="contact" if window is not None else "lift",
                       stroke="" if window is None else f"window-{window+1}",
                       confidence=match["score"])
            if index in accepted_ids:
                accepted.append(refined["profile"])
    rows.append(row)
    diagnostics.append(report)
cap.release()
r.write_track("corrected.csv", rows)
with open("diagnostics.csv", "w", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=list(diagnostics[0]))
    writer.writeheader()
    writer.writerows(diagnostics)
```

The output row schema is directly accepted by `render`. Missing rows keep empty coordinates, while observed rows retain source pixels and registered page positions. Keep the original measurements and record median-profile updates and alignment residuals. A low template score produces a missing row. The finite `max_profile_error` threshold must be calibrated on accepted versus rejected profile examples using the same intensity range, sampling geometry and scale normalization. The example threshold is a placeholder. Boundary optima are rejected even with low residual. `diagnostics.csv` preserves residual, axial offset, candidate match and rejection reason for review. Inspect these diagnostics before freezing the track. Failed frames retain missing coordinates without interpolation.

```sh
python ../clipclues-techniques/techniques/pen-motion-replay/replay.py render input.mp4 --track corrected.csv --output results --fps 60
python -m unittest discover -s ../clipclues-techniques/techniques/pen-motion-replay/tests -p test_precision.py -v
```

The synthetic tests measure fractional translation under slight rotation/zoom, lower-shaft axial correction, flat-patch rejection, missing evidence and cancellation of shared page/camera translation. They establish those numerical properties in controlled images. They do not establish hidden-tip accuracy, perspective validity or contact truth on an arbitrary oblique clip. This module operationalizes the described precision approach without importing private trial data or claiming that its generic defaults reproduce a particular trial.
