"""The ice house film with every clay figure swapped for the rigged CC0 character (see people.py). Same arguments."""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clay  # noqa: E402
import people  # noqa: E402

people.capture()
_finish = clay.finish


def finish(length):
    people.swap_all()
    _finish(length)


clay.finish = finish  # icehouse.py imports finish and person from clay: it gets these
runpy.run_path(os.path.join(HERE, "icehouse.py"), run_name="__main__")
