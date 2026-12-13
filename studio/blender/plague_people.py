"""The plague film with every clay figure swapped for the rigged CC0 character (see people.py). Same arguments.

plague.py has its own person() and renders at its end, so its source is patched in memory: person() is wrapped
to record each figure, and people.swap_all() runs just before the render (or the probe).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import people  # noqa: E402

HATS = {"coif": (0.9, 0.9, 0.86), "brim": (0.12, 0.1, 0.09), "cap": (0.3, 0.27, 0.22)}  # plague.py's hat colours


def swap_all():
    for _, kw, _ in people.PEOPLE:
        if kw.get("hat") in HATS:
            kw.setdefault("hat_color", HATS[kw["hat"]])
    people.swap_all()


path = os.path.join(HERE, "plague.py")
src = open(path).read()
for old, new in (("\ndef person(", "\ndef _clay_person("),
                 ("\ndef yaw_to(", "\nperson = _people.wrap(_clay_person)\n\n\ndef yaw_to("),
                 ('\nif opt.get("probe"):', '\n_swap_all()\nif opt.get("probe"):')):
    assert src.count(old) == 1, old
    src = src.replace(old, new)
exec(compile(src, path, "exec"), {"__name__": "__main__", "__file__": path, "_people": people, "_swap_all": swap_all})
