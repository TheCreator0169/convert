"""CSV and JSON, both ways. Every CSV value stays the text it was: no number or date guessing."""
import csv
import io
import json
from itertools import islice
from pathlib import Path

from .doc_conv import _read
from .process import Cancelled

MAX_BYTES = 50_000_000
MAX_CELLS = 6_000_000  # rows x columns: the output grows with it, far beyond the input (100 000 x 50 passes)


def _check_cells(rows, columns):
    if rows * columns > MAX_CELLS:
        raise RuntimeError(f"table too large: {rows} rows x {columns} columns (limit {MAX_CELLS:,} cells)")


def _unique(header, out_warnings):
    names = []
    for i, h in enumerate(header, 1):
        name = h or f"column {i}"
        n = 2
        while name in names:
            name = f"{h or f'column {i}'}_{n}"
            n += 1
        names.append(name)
    if names != header:
        out_warnings.append("empty or repeated column names were renamed")
    return names


def _csv_to_json(text, warnings):
    csv.field_size_limit(MAX_BYTES)

    def rank(delimiter):
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        header = len(next(reader, []))
        try:
            sample = list(islice(filter(any, csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)), 20))
        except csv.Error:
            sample = []
        even = bool(sample) and len(sample[0]) > 1 and len({len(r) for r in sample}) == 1
        # ", " inside a cell reads as prose, not as a delimiter
        tidy = even and not any(c.startswith(" ") for r in sample for c in r[1:])
        return even, tidy, header

    # same column count on the first rows, then no leading spaces, then the most header columns; "," on a tie
    delimiter = max(",;\t|", key=rank)
    try:
        rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True) if any(r)]
    except csv.Error as e:
        raise RuntimeError(f"not a valid CSV file: {e}") from e
    if len(rows) < 2:
        raise RuntimeError("the CSV needs a header line and at least one row")
    header = rows[0]
    _check_cells(len(rows) - 1, len(header))
    names = _unique(header, warnings)
    out = []
    for n, row in enumerate(rows[1:], 2):
        if any(row[len(names):]):
            raise RuntimeError(f"row {n} has more cells than the header")
        out.append({name: row[i] if i < len(row) else "" for i, name in enumerate(names)})
    return json.dumps(out, ensure_ascii=False, indent=2)


def _no_repeats(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise RuntimeError("a JSON object has the same key twice: one value would be lost")
    return out


def _json_to_csv(text, warnings):
    try:
        data = json.loads(text, object_pairs_hook=_no_repeats, parse_float=str)  # a float keeps its written form
    except json.JSONDecodeError as e:
        raise RuntimeError(f"not a valid JSON file: {e}") from e
    if isinstance(data, list) and data and all(isinstance(r, dict) for r in data):
        header = list(dict.fromkeys(k for r in data for k in r))
        _check_cells(len(data), len(header))
        rows = [header, *([r.get(k) for k in header] for r in data)]
    elif isinstance(data, list) and data and all(isinstance(r, list) for r in data):
        rows = data
    else:
        raise RuntimeError("the JSON must be a list of objects (or a list of lists), not empty")

    def cell(v):
        if v is None:
            return ""
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (dict, list)):
            warnings.append("nested values were written as JSON text")
            return json.dumps(v, ensure_ascii=False)
        return v

    out = io.StringIO(newline="")
    csv.writer(out).writerows([cell(v) for v in row] for row in rows)
    return out.getvalue()


def convert(src, dst, fmt, opts, cancel=None):
    """Returns a warning string when the output does not say everything the input did, else None."""
    if Path(src).stat().st_size > MAX_BYTES:
        raise RuntimeError(f"file too large (limit {MAX_BYTES // 1_000_000} MB)")
    if Path(src).suffix.lower() == "." + fmt.ext:
        raise RuntimeError(f"already a {fmt.label} file")
    warnings = []
    if fmt.id == "json":
        data = _csv_to_json(_read(src, warnings), warnings).encode("utf-8")
    else:
        data = _json_to_csv(_read(src, warnings), warnings).encode("utf-8-sig")  # the BOM makes Excel read the accents
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    Path(dst).write_bytes(data)
    return "; ".join(dict.fromkeys(warnings)) or None
