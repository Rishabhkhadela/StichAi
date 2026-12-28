"""About how long a design takes on a machine, from its finished commands.

These are planning figures for comparing two versions of one design. No machine has
confirmed them. Every assumption stands in ASSUMED, and every result names them.
"""

import math

ASSUMED = dict(
    # A common working speed. The faster machines allow 1,000 and more.
    stitches_per_minute=800,
    # Slow down, tie off, cut, move and start again slowly.
    seconds_per_cut=7,
    # Another needle of the same head. A change of the spool by hand takes longer.
    seconds_per_thread_change=9,
    # The needle bar does not go down, the frame moves one record at a time.
    jumps_per_minute=600,
)


def measure(document):
    """Counts, lengths and the estimate for one native document."""
    count = dict(STITCH=0, JUMP=0, TRIM=0, COLOR_CHANGE=0)
    sewn = lifted = 0.0
    last = (0.0, 0.0)
    for c in document.get("commands", ()):
        if c["op"] in count:
            count[c["op"]] += 1
        if not c["point"]:
            continue
        here = tuple(c["point"])
        if c["op"] == "STITCH":
            sewn += math.dist(last, here)
        elif c["op"] == "JUMP":
            lifted += math.dist(last, here)
        last = here
    seconds = (
        60 * count["STITCH"] / ASSUMED["stitches_per_minute"]
        + 60 * count["JUMP"] / ASSUMED["jumps_per_minute"]
        + count["TRIM"] * ASSUMED["seconds_per_cut"]
        + count["COLOR_CHANGE"] * ASSUMED["seconds_per_thread_change"]
    )
    return dict(
        stitches=count["STITCH"],
        jumps=count["JUMP"],
        cuts=count["TRIM"],
        thread_changes=count["COLOR_CHANGE"],
        sewn_mm=round(sewn, 1),
        needle_up_mm=round(lifted, 1),
        estimated_minutes=round(seconds / 60, 1),
        minutes_for_cuts=round(count["TRIM"] * ASSUMED["seconds_per_cut"] / 60, 1),
        assumed=dict(ASSUMED),
        measured_on_a_machine=False,
    )
