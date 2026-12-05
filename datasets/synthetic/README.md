# Synthetic image fixtures

The Phase 2 generator `tools/generate_phase2_fixtures.py` creates deterministic color-segmentation cases under `datasets/synthetic/phase2/`. They cover transparent/white artwork, letter counters, disconnected same-color islands, nearby red colors, and JPEG compression artifacts.

The Phase 3 generator `scripts/generate_phase3_fixtures.py` creates deterministic geometry cases under `datasets/synthetic/phase3/`:

- `letters_A_B_O_P_R_holes.png`: five letter silhouettes with interior counters.
- `disconnected_same_color.png`: three distinct regions of one color.
- `similar_intentional_colors.png`: adjacent red fills at CIE76 Delta E 8.576.
- `jpeg_compression_artifacts.jpg`: low-quality JPEG with blocking/ringing and fragmented colors.
- `transparent_artwork.png`: alpha transparency, translucent fill, and opaque details.
- `nested_ring_hole_and_island.png`: ring, hole, and nested island.
- `concave_L_shape.png` and `concave_multi-turn.png`: concave polygon boundaries.
- `diagonal_pixel_contacts.png`: diagonal cell contact.
- `single_pixel_white_detail.png`: isolated white foreground pixel.
- `thin_details_and_single_pixel.png`: narrow lines and a one-pixel detail.

The Phase 1 root fixtures are also included in the batch audits. These files support deterministic algorithm tests; they are not a licensed corpus, representative customer designs, or production-quality references.
