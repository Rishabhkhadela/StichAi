# Generic profile capabilities

generic-dst-1 is a versioned engineering policy. machine_profile.json stores the actual hoop, origins, margin, tolerances, movement and record limits. Generic defaults are 100 by 100 mm centered travel, 0.1 mm coordinates, ±121 units per axis, 0.1–12.1 mm needle length, 200,000 records maximum and stationary color change. Source limits can be tighter. See DST_FORMAT_SPECIFICATION.md and the independent decode evidence. There are no physically verified models.

Studio exposes only strict-dst. Required trims and STOP prevent ordinary export. The command-line three-jump convention requires explicit selection. It emits JUMP deltas (2,−2), (−4,4), (2,−2) in grid units. Independent parsing confirms no penetration or net motion. Actual cutting is unverified. Do not infer firmware behavior from the tag. Diagnostic omission is never a machine export.
