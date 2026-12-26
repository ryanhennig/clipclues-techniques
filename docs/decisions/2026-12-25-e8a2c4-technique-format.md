# Technique manifest and isolated local inputs

Date 2026-12-25

Use a versioned JSON catalog with stable technique IDs and repository-relative artifact paths, plus standalone Markdown agent instructions and local Python command-line tools. Keep raw videos, generated artifacts, calibrated tracks and evaluation references outside the reusable catalog. The synthetic exercise creates its own vector-only input at runtime.

Agents and people need a discoverable entry point that stays useful without a specific application, account or dataset. Keeping the blind instructions separate from attribution links reduces accidental answer leakage. Explicit per-frame source timestamps, manual contact labels, optional page registration and stroke IDs make uncertainty and timing inspectable instead of hiding them in a rendered result.

Embedding techniques in application/database code couples reuse to a product. Shipping research media/answer keys undermines input isolation and permission boundaries. An automatic handwriting/contact inference claim exceeds what visible proxy tracking establishes. Uniform frame-number timing loses variable-frame-rate evidence. A single fixed affine transform remains optional for simple fixed-camera scenes, while imported page coordinates support externally calibrated moving/perspective views.

Compare integer presentation timestamps multiplied by the stream time base against rational output ticks, retaining rounded-decimal CSV compatibility only at the import boundary. Floating-point or six-decimal PTS comparisons can skip a nominal 60 Hz frame at its own output tick. Reject an arbitrary epsilon as a timing fix. Exact arithmetic preserves the ordering without admitting future frames. Record the final packet duration and whether it was measured or inferred instead of presenting a guessed tail as observed evidence.
