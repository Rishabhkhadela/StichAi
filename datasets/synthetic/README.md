# Synthetic image fixtures

The image generator tools/generate_phase2_fixtures.py creates five deterministic Phase 2 cases under datasets/synthetic/phase2/:

- transparent_artwork.png: hidden RGB under alpha zero, an opaque white foreground shape and a blue ring with a transparent hole.
- letters_with_holes.png: A and O counters with a shared dark thread color.
- disconnected_same_color.png: three disconnected islands sharing one RGB color.
- similar_intentional_colors.png: two intentional red fills separated by a CIE76 distance between 10 and 15.
- jpeg_compression_artifacts.jpg: four large conceptual colors with severe JPEG blocking/ringing artifacts.

These are algorithm test fixtures, not representative customer logos or production-quality references. The two original Phase 1 fixtures at this directory root are included in the CLI audit as well.
