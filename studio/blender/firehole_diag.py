"""Diagnostic: the fire hole scene with the sun's shadows off, to find what darkens the low shot's horizon."""
import os
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "firehole.py")
src = open(p, encoding="utf-8").read()
off = ("L = sky.sun.data\n"
       "if hasattr(L, 'use_shadow'): L.use_shadow = False\n"
       "if hasattr(L, 'cycles') and hasattr(L.cycles, 'cast_shadow'): L.cycles.cast_shadow = False\n")
assert src.count("finish(LENGTH)") == 1
exec(compile(src.replace("finish(LENGTH)", off + "finish(LENGTH)"), p, "exec"), {"__file__": p, "__name__": "__main__"})
