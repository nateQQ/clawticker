"""Optional daemon modules, switched on with `modules = calendar,bambu` in the config.

A module is a file here with two functions:

    start(cfg)                  called once at startup (open connections, spawn threads); may be omitted
    add_fields(payload, cfg)    called on every /payload request; adds the module's block to `payload`

A module must never raise out of add_fields and must leave the payload alone when it has nothing to say:
the board hides the screen of a module whose block is missing.
"""
import importlib

KNOWN = ("calendar", "bambu")


def enabled(cfg):
    names = [n.strip().lower() for n in cfg.get("modules", "").split(",")]
    return [n for n in names if n in KNOWN]


def load(name):
    return importlib.import_module(f"modules.{name}")
