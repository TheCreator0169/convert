"""CSV and JSON, both ways. Every CSV value stays the text it was: no number or date guessing."""
import csv
import io
import json
from pathlib import Path

from .doc_conv import _read
from .process import Cancelled

MAX_BYTES = 50_000_000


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

    def first_row(delimiter):
        return len(next(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter), []))

    delimiter = max(",;\t|", key=first_row)  # the one that splits the header most; "," on a tie
    try:
        rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True) if any(r)]
    except csv.Error as e:
        raise RuntimeError(f"not a valid CSV file: {e}") from e
    if len(rows) < 2:
        raise RuntimeError("the CSV needs a header line and at least one row")
    header = rows[0]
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
