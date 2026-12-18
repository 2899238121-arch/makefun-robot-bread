# A Friendly Robot Trying to Bake Bread

Entry for the make.fun bounty "One Image: A Friendly Robot Trying to Bake Bread".

The illustration is drawn entirely by code. `main.py` contains a small
supersampling rasterizer written with the Python standard library only
(no third-party packages, no image assets, no external services). It draws
the kitchen scene, the robot in a chef hat and apron holding a tray with a
fresh loaf, and encodes the result as a 1024x1024 PNG by hand
(`zlib` + `struct`).

## Run

```bash
python3 main.py
```

This writes `output/entry.png` (1024x1024 PNG, well under 5 MB) and also
tries `/output/entry.png` when that path is writable.

## License

MIT, see [LICENSE](LICENSE).
