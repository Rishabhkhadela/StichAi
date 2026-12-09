"""Project-owned Tajima DST record and header writer. Axis units are tenths of a mm."""

import unicodedata

# Each place specifies byte, positive X/Y masks and negative X/Y masks.
PLACES = [
    (0, 1, 2, 128, 64),
    (1, 1, 2, 128, 64),
    (0, 4, 8, 32, 16),
    (1, 4, 8, 32, 16),
    (2, 4, 8, 32, 16),
]


def record(op, dx, dy):
    if type(dx) is not int or type(dy) is not int or max(abs(dx), abs(dy)) > 121:
        raise ValueError("displacement outside DST range")
    if op in ("COLOR_CHANGE", "END") and (dx, dy) == (0, 0):
        return bytes([0, 0, 195 if op == "COLOR_CHANGE" else 243])
    if op not in ("JUMP", "STITCH") or (op == "STITCH" and dx == dy == 0):
        raise ValueError("unsupported movement")
    data = bytearray([0, 0, 131 if op == "JUMP" else 3])
    for byte, xpos, xneg, ypos, yneg in PLACES:
        for value, pos, neg in [(dx, xpos, xneg), (dy, ypos, yneg)]:
            digit = (value + 1) % 3 - 1
            if digit:
                data[byte] |= pos if digit == 1 else neg
        dx = (dx + 1) // 3
        dy = (dy + 1) // 3
    return bytes(data)


def encode(name, rows):
    if (
        not rows
        or rows[-1] != ("END", 0, 0)
        or any(op == "END" for op, _, _ in rows[:-1])
    ):
        raise ValueError("terminal END required")
    body = b"".join(record(*row) for row in rows)
    label = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    label = (
        "".join(c if c.isalnum() or c in " -_" else "_" for c in label)[:16]
        or "StitchAI"
    )
    x = y = left = right = up = down = colors = 0
    for op, dx, dy in rows:
        x += dx
        y += dy
        left = max(left, -x)
        right = max(right, x)
        up = max(up, y)
        down = max(down, -y)
        colors += op == "COLOR_CHANGE"
    if max(left, right, up, down) > 99999 or len(rows) > 9999999 or colors > 999:
        raise ValueError("header field overflow")
    header = (
        f"LA:{label:<16}\rST:{len(rows):7d}\rCO:{colors:3d}\r+X:{right:5d}\r-X:{left:5d}\r"
        f"+Y:{up:5d}\r-Y:{down:5d}\rAX:{'+' if x>=0 else '-'}{abs(x):5d}\r"
        f"AY:{'+' if y>=0 else '-'}{abs(y):5d}\rMX:+    0\rMY:+    0\rPD:******\r"
    )
    return (header.encode("ascii") + b"\x1a").ljust(512, b" ") + body
