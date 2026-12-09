"""Independent strict reader for the documented generic DST subset."""

import re


def decode(data, max_records=200000):
    length = len(data) - 512
    if length < 3 or length % 3 or length // 3 > max_records:
        raise ValueError("invalid DST length or resource limit")
    header, sep, pad = data[:512].partition(b"\x1a")
    if not sep or pad.strip(b" "):
        raise ValueError("invalid header padding")
    fields = {}
    for line in header.decode("ascii").rstrip("\r").split("\r"):
        key, colon, value = line.partition(":")
        if not colon or key in fields:
            raise ValueError("invalid header field")
        widths = {
            "LA": 16,
            "ST": 7,
            "CO": 3,
            "+X": 5,
            "-X": 5,
            "+Y": 5,
            "-Y": 5,
            "AX": 6,
            "AY": 6,
            "MX": 6,
            "MY": 6,
            "PD": 6,
        }
        if key in widths and len(value) != widths[key]:
            raise ValueError("invalid header field width")
        if key in ("AX", "AY", "MX", "MY") and not re.fullmatch(r"[+-] *[0-9]+", value):
            raise ValueError("invalid signed header field")
        if key in ("ST", "CO", "+X", "-X", "+Y", "-Y") and not re.fullmatch(
            r" *[0-9]+", value
        ):
            raise ValueError("invalid numeric header field")
        fields[key] = value.strip()
    required = "LA ST CO +X -X +Y -Y AX AY MX MY PD".split()
    if set(required) - fields.keys():
        raise ValueError("missing header field")
    rows = []
    points = [(0, 0)]
    x = y = 0
    for i in range(512, len(data), 3):
        a, b, c = data[i : i + 3]
        if c in (195, 243):
            if a or b or (c == 243 and i != len(data) - 3):
                raise ValueError("invalid control or trailing data")
            op = "END" if c == 243 else "COLOR_CHANGE"
            dx = dy = 0
        else:
            if c & 195 not in (3, 131):
                raise ValueError("unsupported control bits")
            op = "JUMP" if c & 128 else "STITCH"

            def pair(byte, p, n):
                plus, minus = (byte >> p) & 1, (byte >> n) & 1
                if plus and minus:
                    raise ValueError("conflicting displacement bits")
                return plus - minus

            dx = (
                pair(a, 0, 1)
                + 3 * pair(b, 0, 1)
                + 9 * pair(a, 2, 3)
                + 27 * pair(b, 2, 3)
                + 81 * pair(c, 2, 3)
            )
            dy = (
                pair(a, 7, 6)
                + 3 * pair(b, 7, 6)
                + 9 * pair(a, 5, 4)
                + 27 * pair(b, 5, 4)
                + 81 * pair(c, 5, 4)
            )
            if dx == dy == 0 and op == "STITCH":
                raise ValueError("zero stitch")
        x += dx
        y += dy
        rows.append((op, dx, dy))
        points.append((x, y))
    if rows[-1][0] != "END":
        raise ValueError("missing END")
    xs, ys = zip(*points)
    expected = dict(
        ST=len(rows), CO=sum(op == "COLOR_CHANGE" for op, _, _ in rows), AX=x, AY=y
    )
    expected.update({"+X": max(xs), "-X": -min(xs), "+Y": max(ys), "-Y": -min(ys)})
    for key, value in expected.items():
        raw = fields[key].replace(" ", "")
        if not re.fullmatch(r"[+-]?\d+", raw) or int(raw) != value:
            raise ValueError("header disagrees with records: " + key)
    return dict(header=fields, rows=rows, points=points)
