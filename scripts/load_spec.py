"""load_spec.py - load and validate the 240Blend spec JSONs.

Pure Python (no bpy needed), so it can also be run from a normal terminal:
    python3 scripts/load_spec.py [--strict] [--spec-dir DIR]

Contract: specs/SCHEMA.md. Units in the specs are millimetres; Blender scripts
use metres (1 BU = 1 m) via mm_to_m().

Public API
    load_specs(spec_dir=None, strict=False, files=SPEC_FILES) -> dict id -> entry
    require(specs, *ids)            -> raises SpecError with a clear message
    get_entry(specs, id)
    value_mm(specs, id, key=None)   -> float  (value_mm, or values_mm/dims[key])
    value_m(specs, id, key=None)
    mm_to_m(x), m_to_mm(x), vec_mm_to_m(seq_or_dict)
    REFUSED   dict id -> reason for entries that were rejected
    GAPS      list of gap records reported by the spec files

Validation rules (an entry that fails is REFUSED = not returned):
    - must be a dict with a string "id", unique across files
    - must have "confidence" in {measured, published, derived, estimated}
    - must have a "sources" list; non-empty for measured/published. For
      derived/estimated an empty list is tolerated only with a "derivation"
    - derived/estimated REQUIRE "derivation"
    - must carry value_mm | values_mm | dims  (unless it is a pure colour
      entry with "hex")
    - estimated entries are loaded but a warning is printed.
"""
import difflib
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quiet_log as ql  # noqa: E402

SPEC_FILES = ("body.json", "interior.json", "materials.json",
              "wheels.json", "lighting.json", "glass.json")
CONFIDENCES = ("measured", "published", "derived", "estimated")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

REFUSED = {}
GAPS = []
WARNINGS = []


class SpecError(RuntimeError):
    """Raised for missing/invalid spec data."""


# ---------------------------------------------------------------- units
def mm_to_m(x):
    return float(x) / 1000.0


def m_to_mm(x):
    return float(x) * 1000.0


def vec_mm_to_m(v):
    """dict {'x':..} or sequence (mm) -> tuple (m)."""
    if isinstance(v, dict):
        return tuple(mm_to_m(v[k]) for k in ("x", "y", "z"))
    return tuple(mm_to_m(c) for c in v)


# ---------------------------------------------------------------- locating
def find_spec_dir(explicit=None):
    """explicit arg > $VOLVO_SPEC_DIR > <script dir>/../specs > <blend dir>/specs > cwd/specs."""
    cands = []
    if explicit:
        cands.append(explicit)
    if os.environ.get("VOLVO_SPEC_DIR"):
        cands.append(os.environ["VOLVO_SPEC_DIR"])
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        cands.append(os.path.join(here, "..", "specs"))
    except NameError:  # Blender Text Editor
        pass
    try:
        import bpy
        if bpy.data.filepath:
            bdir = os.path.dirname(bpy.data.filepath)
            cands += [os.path.join(bdir, "specs"), os.path.join(bdir, "..", "specs")]
    except Exception:
        pass
    cands.append(os.path.join(os.getcwd(), "specs"))
    for c in cands:
        c = os.path.normpath(c)
        if os.path.isdir(c):
            return c
    raise SpecError("Spec directory not found. Tried: " + ", ".join(os.path.normpath(c) for c in cands)
                    + ". Set VOLVO_SPEC_DIR or pass spec_dir.")


# ---------------------------------------------------------------- validation
def _has_value(e):
    return any(k in e for k in ("value_mm", "values_mm", "dims"))


def _validate(e):
    """Return None if OK else a reason string."""
    if not isinstance(e, dict):
        return "entry is not an object"
    if not isinstance(e.get("id"), str) or not e["id"]:
        return "missing string 'id'"
    conf = e.get("confidence")
    if conf is None:
        return "missing 'confidence'"
    if conf not in CONFIDENCES:
        return "confidence %r not one of %s" % (conf, "/".join(CONFIDENCES))
    if "sources" not in e or not isinstance(e["sources"], list):
        return "missing 'sources' list"
    if conf in ("measured", "published") and not e["sources"]:
        return "'sources' is empty but confidence is %s" % conf
    if conf in ("derived", "estimated"):
        if not str(e.get("derivation", "")).strip():
            return "confidence %s requires 'derivation'" % conf
    for i, s in enumerate(e["sources"]):
        if not isinstance(s, dict) or not (s.get("url") or s.get("quote") or s.get("figure")):
            return "sources[%d] has no url/quote/figure" % i
    if not _has_value(e) and not any(k in e for k in ("hex", "params", "notes")):
        return "no value_mm / values_mm / dims / hex / params / notes"
    if "hex" in e and not HEX_RE.match(str(e["hex"])):
        return "hex %r is not #RRGGBB" % e["hex"]
    return None


def _warn(msg):
    WARNINGS.append(msg)
    ql.warn("[load_spec] WARNING: " + msg)


# ---------------------------------------------------------------- loading
def load_specs(spec_dir=None, strict=False, files=SPEC_FILES, quiet=False):
    """Load all spec files. Returns dict id -> entry (entry gets '_assembly', '_file').

    strict=True: any refused entry, unreadable file or duplicate id raises SpecError.
    strict=False: bad entries are dropped (recorded in REFUSED) and reported.
    Missing files are a warning (other agents write them in parallel).
    """
    REFUSED.clear()
    GAPS.clear()
    WARNINGS.clear()
    d = find_spec_dir(spec_dir)
    specs = {}
    problems = []
    n_est = 0
    for fn in files:
        path = os.path.join(d, fn)
        if not os.path.isfile(path):
            _warn("spec file missing: %s (ids from it will be unavailable)" % path)
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError) as ex:
            problems.append("%s: cannot parse (%s)" % (fn, ex))
            continue
        entries = doc.get("entries") if isinstance(doc, dict) else None
        if not isinstance(entries, list):
            problems.append("%s: no 'entries' list" % fn)
            continue
        for g in doc.get("gaps", []) or []:
            if isinstance(g, dict):
                g = dict(g, _file=fn)
            GAPS.append(g)
        for e in entries:
            why = _validate(e)
            eid = e.get("id", "<no id>") if isinstance(e, dict) else "<non-object>"
            if why is None and eid in specs:
                why = "duplicate id (already defined in %s)" % specs[eid]["_file"]
            if why:
                REFUSED[eid] = "%s: %s" % (fn, why)
                problems.append("%s: entry %r refused - %s" % (fn, eid, why))
                continue
            if e["confidence"] == "estimated":
                n_est += 1
                if not quiet:
                    _warn("%s: %r is ESTIMATED (%s)" % (fn, eid, str(e.get("derivation", ""))[:80]))
            e = dict(e)
            e["_assembly"] = doc.get("assembly", os.path.splitext(fn)[0])
            e["_file"] = fn
            specs[eid] = e
    for p in problems:
        ql.warn("[load_spec] REFUSED: " + p)
    if strict and problems:
        raise SpecError("%d spec problem(s):\n  " % len(problems) + "\n  ".join(problems))
    if not quiet:
        ql.warn("[load_spec] loaded %d entries from %s (%d estimated, %d refused, %d gaps)"
              % (len(specs), d, n_est, len(REFUSED), len(GAPS)))
    return specs


# ---------------------------------------------------------------- access
def get_entry(specs, eid):
    if eid in specs:
        return specs[eid]
    msg = "Spec id %r not found." % eid
    if eid in REFUSED:
        msg += " It exists but was REFUSED: %s" % REFUSED[eid]
    else:
        close = difflib.get_close_matches(eid, list(specs), n=4, cutoff=0.5)
        if close:
            msg += " Close ids: %s." % ", ".join(close)
        msg += " (Is the spec file written yet? Loaded %d ids.)" % len(specs)
    raise SpecError(msg)


def require(specs, *ids):
    """Ensure all ids are present; raise one SpecError listing every missing id."""
    missing = [i for i in ids if i not in specs]
    if missing:
        lines = []
        for i in missing:
            if i in REFUSED:
                lines.append("  %s  (refused: %s)" % (i, REFUSED[i]))
            else:
                close = difflib.get_close_matches(i, list(specs), n=3, cutoff=0.5)
                lines.append("  %s%s" % (i, ("  (close: %s)" % ", ".join(close)) if close else ""))
        raise SpecError("Required spec ids missing:\n" + "\n".join(lines))
    return [specs[i] for i in ids]


def value_mm(specs, eid, key=None):
    """Scalar mm for an entry. For vector/dims entries pass key ('x','y','z' or dims name)."""
    e = get_entry(specs, eid)
    if "value_mm" in e and key is None:
        return float(e["value_mm"])
    for field in ("values_mm", "dims"):
        if field in e:
            if key is None:
                raise SpecError("Entry %r is a vector/dims entry; pass key= one of %s"
                                % (eid, sorted(e[field])))
            if key not in e[field]:
                raise SpecError("Entry %r has no key %r (has %s)" % (eid, key, sorted(e[field])))
            return float(e[field][key])
    if "value_mm" in e:
        return float(e["value_mm"])
    raise SpecError("Entry %r has no numeric value (colour-only?)" % eid)


def value_m(specs, eid, key=None):
    return mm_to_m(value_mm(specs, eid, key))


def tolerance_mm(specs, eid, default=None):
    e = get_entry(specs, eid)
    if "tolerance_mm" in e:
        return float(e["tolerance_mm"])
    if default is not None:
        return default
    raise SpecError("Entry %r has no tolerance_mm" % eid)


def hex_to_linear_rgb(h):
    """'#RRGGBB' (sRGB) -> (r, g, b) linear floats for Blender."""
    h = h.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


if __name__ == "__main__":
    ql.init("load_spec")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    strict = "--strict" in argv
    sd = argv[argv.index("--spec-dir") + 1] if "--spec-dir" in argv else None
    try:
        s = load_specs(sd, strict=strict)
    except SpecError as ex:
        ql.error(ex)
        sys.exit(2)
    for k, v in sorted(s.items()):
        ql.info("%-34s %-9s %s" % (k, v["confidence"], v.get("value_mm", v.get("values_mm", v.get("dims", v.get("hex"))))))
    ql.summary("[load_spec] %d entries loaded, %d refused, %d gaps" % (len(s), len(REFUSED), len(GAPS)))
