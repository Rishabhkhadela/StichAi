# Lettering evaluation

The 20 project-drawn glyphs in datasets/phase12_3 include A, B, C, D, E, H, I, O, P, R, S, T, X, Y, 0, 8 and lowercase i, b, n, a. The script uses literal bitmap rows, with no font dependency or recognition step. Analysis uses connected components, graph degree, counters, envelope width, exact partition eligibility and the same strategy gates as any other artwork.

Only glyph-E and glyph-lower_a produced strict files in this set. The original regression T is a different drawing with a longer bar and different dimensions. Width normalization makes the narrow lower-case i unusually tall. Its hoop failure remains in the denominator. Inspect lettering_benchmark.json for paths, component counts and rejection reasons. Counter preservation takes priority over yield. No arbitrary font, text layout or script support is implied.
