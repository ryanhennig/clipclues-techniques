# ClipClues techniques

**Reusable, inspectable video techniques for people and agents.** Start with an instruction sheet, run a local tool, and keep the evidence beside the result.

![Synthetic pen tracking and accumulating marks](techniques/pen-motion-replay/preview.gif)

*Generated vector-only footage. Yellow marks the tracked proxy and pink marks its registered position.*

## Start here

[**Pen motion replay →**](techniques/pen-motion-replay/README.md) puts permitted original footage beside accumulating pen marks. It preserves source presentation timestamps, exposes missing tracking, and leaves contact judgments to a human.

```sh
python -m pip install -r techniques/pen-motion-replay/requirements.txt
python techniques/pen-motion-replay/replay.py demo --output demo-output
```

Requires Python 3.10+, FFmpeg and ffprobe on your PATH. Open `demo-output/render/replay.mp4` for the silent side-by-side replay, `clean.png` for the marks, and the CSV files for the evidence. The demo generates its own vector-only video. No downloads, accounts, people, or research material.

## Use with an agent

Paste [the standalone instructions](techniques/pen-motion-replay/INSTRUCTIONS.md) into your agent. Provide a permitted raw video separately. Read the [technique guide](techniques/pen-motion-replay/README.md) for tracking, registration, manual corrections and limitations.

[`catalog.json`](catalog.json) is the discovery entry point. Schema version `1` contains a `techniques` array. Each entry has a stable `id`, human-readable `title` and `summary`, `tags`, semantic `version`, and repository-relative `instructions` and named `artifacts` paths. Unknown fields may be ignored. Breaking catalog shape changes increment `schema_version`. Incompatible technique behavior increments its major version. Keep identifiers stable when titles change.

## Credits

The pen motion replay technique is inspired by public demonstrations by **SkalskiP ([@skalskip92](https://x.com/skalskip92))**. See the [first post](https://x.com/skalskip92/status/2132499277264105716) and [second post](https://x.com/skalskip92/status/2132156440534270400). These links are deliberately outside the blind agent instructions. No media or answer keys from those posts are included.
