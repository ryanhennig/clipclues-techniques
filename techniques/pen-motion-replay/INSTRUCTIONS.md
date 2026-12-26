# Pen motion replay — standalone agent instructions

Produce an inspectable geometric replay and report the limits of what it establishes. Use only a permitted raw video of staged/consented participants, or public figures appearing in public broadcasts. Do not use this technique to infer passwords, access codes, authentication secrets, or other credentials. Stop if the task falls outside that scope. Do not search for private material or credentials.

## Adaptable task message

> Use the supplied permitted raw video to build a time-aligned geometric pen replay. Keep references and reveals unavailable. Track visible evidence, label contact and uncertainty manually, register the page, and export the replay, clean image and per-frame data. Freeze the artifacts before interpretation and report the checks you exercised.

## 1. Isolate the evidence

Place the raw input, working tracks and outputs in a separate private workspace. Keep references, captions, transcripts, commentary, answer keys and reveals unavailable during tracking and calibration. Do not use OCR, network searches or inferred words to choose a track or orientation. Record the exact input identity privately, its duration, decoded dimensions, presentation timestamps, and preprocessing. Do not publish media or local paths with a reusable technique.

For a fresh reader, create a new session with no prior messages, reference links or shared answer files. Give it only these instructions and a permitted input containing no reveal frames. Prepare any crop or time selection before handoff, then inspect its first and last frames for captions and reveals. Record the original file identity, selected original time interval, crop rectangle, any timestamp shift and the mapping back to original PTS. Keep the full original and reference links outside the reader's accessible workspace. If the reader has already seen a reveal, record that exposure and start a new reader for a blind run.

Before inspecting any answer, write down the evaluation method. Include geometric tracking error on manually checked frames, missing-frame coverage, contact-label agreement, timing error bounded by the output tick, and explicit criteria for any later interpretation. Set acceptance thresholds appropriate to the source resolution. Keep reconstruction quality and answer accuracy separate.

## 2. Establish what is observable

Inspect representative source frames, motion and occlusions. Choose either a physically visible tip or a clearly identified proxy. State which. A hidden tip cannot be recovered exactly from a visible barrel without assumptions about its offset, depth and changing tilt. Mark uncertainty instead of claiming tip truth. A tracker confidence score measures matching. Contact and semantic certainty require separate evidence.

Identify the page plane and camera orientation independently of the putative writing. Document whether the source faces the writer, is mirrored, is rotated, or shows a moving page. Calibrate contact location relative to the proxy using visible evidence. Use fixed affine calibration only for a fixed camera/page and an adequate approximately planar view. Perspective distortion requires a calibrated homography or equivalent page registration. Moving paper/camera requires per-frame registration into a stable page plane. If landmarks are not visible, state the resulting ambiguity and retain separate plausible calibrations without selecting by an expected word.

## 3. Track and label manually supported contact

Retain one numeric row for every source video frame, preserving its actual presentation timestamp, including variable frame rate and nonzero starts. Track source pixel `x,y` for the tip/proxy. Optionally provide registered `page_x,page_y` in consistent page units. A simple color marker or seed template helper is suitable for a fixed camera with a visible distinctive feature. Inspect its output. Correct errors in a separate version and record corrections. Never smooth across an occlusion or invent missing positions.

Label every frame `contact`, `lift` or `missing`. Estimate contact windows manually from visible evidence and review any velocity cues against the frames. A single-frame contact is a dot. If contact is ambiguous, mark missing and record why. Use separate candidate tracks if needed. A lift or missing sample must break the stroke. Use an explicit stroke identifier to separate two contacts on consecutive frames when a lift occurred between samples. Keep a raw track and a corrected/calibrated track.

## Practical refinement recipe for panning or sloping pages

Use this when the simple color/template helper is insufficient. Implement this custom tracking/calibration procedure separately from the CLI. Keep raw observations, derived coordinates and parameter choices separately inspectable.

1. Crop near the previous visible shaft. Select its lowest visibly supported shaft point. Exclude shadow pixels when choosing it. Match a bank of rotated shaft templates, retain competing peaks and inspect failures. Refine a non-boundary match peak to subpixel precision with `delta = (s[-1]-s[+1]) / (2*(s[-1]-2*s[0]+s[+1]))` on each score axis when the denominator is stable and `abs(delta)<=0.5`. Otherwise retain pixel precision. An alternative is the axial intensity-gradient peak along the estimated shaft direction. Neither makes an occluded tip observable.
2. Fit visible page edges robustly, rejecting hand/shadow outliers. Estimate local slope, a stable page corner and scale each frame. For a locally planar sloping view, an illustrative local coordinate model is `u=(x-cx)/sx`, `v=(y-cy-m*(x-cx))/sy`, with corner `(cx,cy)`, edge slope `m` and independently measured scales `sx,sy`. Track page expansion through changing scales. Check this approximation on unused landmarks. Use a homography for stronger perspective and report the residual error of the chosen model.
3. If only a barrel cap is visible, track cap `c(t)` and changing unit shaft axis `a(t)`. Candidate hidden tips are `c(t)+L*a(t)` for several independently plausible projected lengths. Keep each length labeled as a hypothesis. Compare these with a separately calibrated page-depth intersection where camera/depth evidence supports it.  2D footage alone does not establish that intersection. Label pixel measurements as observed, fitted slope/axis as estimates, and hidden lengths/depth as hypotheses. Reject hypotheses that fail visible-contact checks without selecting the one that spells a word.
4. Plot registered relative height, speed, shaft angle and shadow/contact cues against actual PTS. Propose candidate contact/lift intervals from the plots, then inspect source frames and manually confirm or mark missing. Check pauses and isolated dots individually. Do not apply minimum-stroke-length erasure. Smooth only inside each confirmed stroke, never across lifts/missing intervals, and preserve an unsmoothed track for comparison.

```text
for each source PTS:
    shaft_candidates = rotated_template_bank(local_crop)
    observed_proxy, axis, uncertainty = subpixel_refine_and_review(shaft_candidates)
    corner, slope, scale, residual = robust_page_landmark_fit(frame)
    for each independently plausible hidden_tip_model:
        page_xy = register(candidate_tip(observed_proxy, axis), corner, slope, scale)
        save observed source xy, candidate page_xy, residual, uncertainty
review height/speed/shadow plots against frames -> manual states and stroke IDs
smooth each accepted stroke separately -> export CSV. Freeze before interpretation
```

Timing and multiple motion clusters do not prove letters. Long diagonal travel can be an artifact of fixed shaft length under changing tilt. Escalate measurement precision or retain ambiguity. Do not substitute guesses.

The optional `precision.py` artifact implements rotated gray template matching with a tip anchor, quadratic peak localization, robust temporal-median shaft-profile alignment and parameterized page registration. Use the worked guide example to supply measured page calibration and manually accepted profile frames. It leaves weak detections missing and makes no contact or hidden-tip truth claim. Its synthetic tests establish spatial behavior under controlled transforms. Real geometry still requires visible validation.

## 4. Render without looking ahead

Use a local renderer that preserves exact integer source PTS multiplied by stream time base and uses rational output ticks internally. Rounded decimal CSV compatibility must not delay native-rate frames. Record whether the last-frame duration is measured or inferred. At each output time, display only the latest source frame at or before that time and accumulate only marks already reached. Process all intermediate source frames, even if shorter than an output tick. Never connect across lift, missing data, or changed stroke identifiers. Render isolated dots. Keep original footage and marks in separate legible panels with elapsed time, displayed source PTS, state and a contrasting cursor. A cursor during lift is not ink. Export a clean image without labels/cursor and an inspectable per-frame numeric CSV. Exclude original audio unless a separately validated audio sync method is explicitly provided.

The local CLI convention is `pts,x,y,state` with optional `page_x,page_y,stroke,confidence`. `pts` is original `ffprobe` `best_effort_timestamp_time` in seconds. Source coordinates use an upper-left origin. Page coordinate pairs must cover all non-missing rows or none. Contact/lift require source coordinates. Missing may leave them blank. Fixed affine calibration maps source coordinates into page coordinates when explicit page coordinates are absent. Record all transforms, bounds, manual labels, uncertainty and the chosen output tick. Automatic fit may use full-track spatial bounds for framing only. No future ink may appear.

### Run the supplied local artifacts

From this catalog's repository root, with Python 3.10+, FFmpeg and ffprobe available.

```sh
python -m pip install -r techniques/pen-motion-replay/requirements.txt
python techniques/pen-motion-replay/replay.py demo --output demo-output
python -m unittest discover -s techniques/pen-motion-replay/tests -v
python techniques/pen-motion-replay/replay.py track input.mp4 --seed 152 88 --contacts contacts.json --output raw-track.csv
cp raw-track.csv corrected.csv
# Review the copy against source frames and edit positions, states and calibration.
python techniques/pen-motion-replay/replay.py render input.mp4 --track corrected.csv --output results --fps 60
```

The seed coordinates, input filename and contact windows shown here are placeholders. Replace the seed with a visible point in your first decoded frame and measure windows from your own source PTS. Create `contacts.json` as ordered, non-overlapping inclusive PTS pairs, for example `[[0.4,1.2],[1.76,1.76]]`. Each must match at least one source frame. The helper assigns each window its own stroke ID. For an independently tracked source, import the same CSV schema instead of running `track`. Add calibrated per-frame `page_x,page_y` before rendering a moving/sloping page. Optionally set `--page-bounds xmin ymin xmax ymax` in those units. Keep results in a separate directory from supplied inputs. Inspect `results/replay.mp4`, `clean.png`, `track.csv`, `timeline.csv` and `metadata.json`. Validate the exercised path with geometric and timing evidence.

To rerun from a different folder, pass the script path separately from your private input and output paths. Replace the relative catalog location below with the location of your checkout.

```sh
technique_root="../clipclues-techniques"
python "$technique_root/techniques/pen-motion-replay/replay.py" render input.mp4 --track corrected.csv --output results --fps 60
```

## 5. Freeze, evaluate, then interpret separately

Freeze the track, contact labels, orientation, transforms, clean image and replay before accessing any reference or attempting semantic interpretation. Record checksums or an immutable revision in the private handoff. Evaluate geometric and temporal quality against the predeclared method first. Report observed evidence, unobserved intervals, calibration assumptions, alternative plausible geometry, errors and uncertainty. Do not call a plausible word a verified reconstruction.

If interpretation is subsequently requested, do it as a separate stage using only the frozen artifacts. Record predictions and confidence before a reveal. Compare against any authorized evaluation reference only afterward. Do not tune calibration retroactively and report that as blind success. A reveal may motivate a separately labeled follow-up experiment, never a rewritten original result.

## 6. Handoff and attribution

Deliver the replay, clean image, raw and corrected per-frame tracks, output-tick/source-PTS mapping, calibration/contact notes, exact runnable command and dependency versions, and evidence of the tested path. Include source permission/provenance and appropriate attribution in the private report. Do not retrieve public inspiration links until blind work is frozen. Publish only authorized artifacts, never private input paths, media, identity details or answer keys as part of a generic catalog.

If tracking drops out, inspect and mark missing rather than extrapolate. If page motion drives the trace, redo page registration. If a path seems reversed, use independently visible orientation evidence. If frame counts/PTS disagree, stop and diagnose the exact input/decoder rather than resample silently. If tool access fails, report the missing capability and preserve a resumable handoff. State precisely what was exercised. An encoded file alone does not prove geometric or temporal correctness.
