"""Quiet logging for the Blender scripts (pure Python, no bpy).

Everything is written to <repo>/logs/<scriptname>_<YYYY-MM-DD>.txt.
Only errors and ONE summary line reach stdout, so agent context stays small.

    import quiet_log as ql
    ql.init("verify_dimensions")
    ql.info("per-item detail")      # log file only
    ql.warn("odd but non-fatal")    # log file only, counted in the summary
    ql.error("this failed")         # log file AND printed
    ql.summary("12 checks: 12 pass")  # log file AND printed (adds warn count + log path)
"""
import datetime
import os
import sys

_S = {"name": "scripts", "path": None, "warn": 0, "err": 0}


def _root():
    return os.environ.get("VOLVO_REPO_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def init(name):
    _S["name"] = name
    _S["path"] = None
    _S["warn"] = _S["err"] = 0


def path():
    if _S["path"] is None:
        d = os.path.join(_root(), "logs")
        os.makedirs(d, exist_ok=True)
        _S["path"] = os.path.join(d, "%s_%s.txt" % (_S["name"], datetime.date.today().isoformat()))
    return _S["path"]


def _write(level, msg):
    with open(path(), "a") as f:
        f.write("%s %-5s %s\n" % (datetime.datetime.now().strftime("%H:%M:%S"), level, msg))


def info(msg):
    _write("INFO", msg)


def warn(msg):
    _S["warn"] += 1
    _write("WARN", msg)


def error(msg):
    _S["err"] += 1
    _write("ERROR", msg)
    print(msg, file=sys.stderr)


def summary(msg):
    extra = " | %d warning(s)" % _S["warn"] if _S["warn"] else ""
    line = "%s%s | log: %s" % (msg, extra, os.path.relpath(path(), os.getcwd()))
    _write("SUMM", line)
    print(line)
