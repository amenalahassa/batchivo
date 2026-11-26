# modeling/design

Scripts build123d produced by the preflight skill (`.claude/skills/preflight`), one folder per part:

```
modeling/design/<slug>/
├── <slug>_sketch.py   # 2D sketch with dimensions, read from params.yaml (/preflight sketch)
├── <slug>.py          # 3D model, read from params.yaml (/preflight design)
└── exports            # SVG/DXF/PNG/STEP/STL: generated, not committed
```

Scripts are the source and are committed. Generated files (`*.svg`, `*.dxf`, `*.png`, `*.step`,
`*.stl`, `*.3mf`) are ignored by git; the validated sketch and the STEP go to Batchivo.

Run a script without the MCP server:

```powershell
uv run --python 3.12 --with "build123d>=0.13,<0.14" --with build123d-drafting-helpers python modeling/design/<slug>/<slug>_sketch.py
```
