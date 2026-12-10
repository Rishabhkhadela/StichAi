# Inspecting a design

Open a sample's **simulator.html** in a desktop browser. Its scene is embedded and works offline. **Open scene** loads another simulation_scene.json. Use the CLI to verify native documents and decode machine files before opening them in the viewer.

- Use the timeline, Start, End and single-command controls to inspect the exact prefix. Play advances on illustrative timing. Select a thread block to move to its first command. Choose All blocks, Selected only or Through selected to filter deposition. Block end jumps to the end of the selected block.
- Choose Thread appearance or Technical for stitch paths. Stitch length and Penetration density use the actual commands. Use Coordinate overlay, the opacity slider or the side-by-side view to inspect rounding differences. The original view is on the left in side-by-side mode. Invalid rounded geometry is red. Unknown metadata disables unavailable comparisons.
- Drag to pan, scroll to zoom, or fit the design or known hoop. Click a deposited stitch to inspect its coordinates and provenance. Orange indicates needle-up travel and magenta indicates native logical trims when travel is enabled.
- Use the fabric selector, lighting slider and unknown-color swatch for display. The original thread chart is unchanged. Review the warnings before using any machine export.

From the checkout root, Linux and PowerShell use the same commands:

```sh
python -m pip install -e packages/embroidery-engine
stitchai-simulate --stai outputs/phase9/near-hole/design.stai --output outputs/phase10/rejection-demo
stitchai-simulate --dst outputs/phase9/red-blue-red/design.dst --stai outputs/phase9/red-blue-red/design.stai --manifest outputs/phase9/red-blue-red/export_manifest.json --chart outputs/phase9/red-blue-red/thread_chart.json --output outputs/phase10/revisit-demo
stitchai-simulate --dst outputs/phase9/long-jump/design.dst --percent 50 --size 1024 --output outputs/phase10/jump-demo
stitchai-simulate --help
```

For browser development, run `node apps/simulator/build.mjs` with Node 24, then regenerate the relevant scene. The output directory is sufficient for offline use. An optional local server can be started with `python -m http.server 8000 --bind 127.0.0.1 --directory outputs/phase10`; open /multiple-layers/simulator.html. No external service or API key is required.
