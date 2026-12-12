# blender-render-farm

Renders Blender scenes on GitHub Actions runners (Cycles on CPU), split across many machines by frame range.

- `studio/blender/job.json` says what to render. Pushing a change to it starts `blender-render`:
  `"full": false` renders a few preview stills, `"full": true` renders every frame and joins them into `clean.mp4`.
- `studio/blender/probe.txt` lists scripts (one per line) to build without rendering (`blender-probe`). Each build runs
  `scenecheck.py`: per shot (first, middle, last frame) it lists people hanging above the ground, people passing
  through solid objects, props that touch nothing, people whose head is cut or who are under 6% of the frame height,
  and the meshes newly in view. Run it before every render; results are also uploaded as `scenecheck-*.json`.
- `.github/actions/blender` installs Blender 4.2 LTS and the free Quaternius animal packs.

Animal models: Quaternius (https://quaternius.com), CC0 1.0 public domain. See `studio/blender/animals/LICENSE.txt`.
