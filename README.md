# blender-render-farm

Renders Blender scenes on GitHub Actions runners (Cycles on CPU), split across many machines by frame range.

- `studio/blender/job.json` says what to render. Pushing a change to it starts `blender-render`:
  `"full": false` renders a few preview stills, `"full": true` renders every frame and joins them into `clean.mp4`.
- `studio/blender/probe.txt` names a script to build without rendering (`blender-probe`), for debugging.
- `.github/actions/blender` installs Blender 4.2 LTS and the free Quaternius animal packs.

Animal models: Quaternius (https://quaternius.com), CC0 1.0 public domain. See `studio/blender/animals/LICENSE.txt`.
