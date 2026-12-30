# Director contract (self-written fallback)

Use this when the bundled forest-laoli-h3 files are unavailable or the context
is too small for the full reference set.

1. Lock G0 before anything: Ref2VA, aspect 9:16 or 16:9 (never auto), one
   segment 4-15 s, style base, asset mode M2, seam policy, language.
2. Asset list: character (3-view board, 4:3 @ 2.0 MP), scene (single straight
   main view at film aspect @ 2.0 MP), prop (1:1 @ 1.0 MP), frame anchor
   (film aspect @ 2.0 MP, first/last/composition). At most 9 image slots.
   Only visible traits: age band, hair, facial marker, clothing, build.
3. Shots: one segment = one generation. First shot has no timestamp; later
   shots start with `At MM:SS.mmm,`. 4 s -> 1-2 cuts, 8 s -> 2-4, 12 s -> 3-6,
   15 s -> 5-8. Each cut <= 70 words; end on a positive hold sentence.
4. H3 body text is English only; dialogue stays in `<d>[Chinese] ... </d>`;
   no negative words, no meta-description, no abstract adjectives.
5. Six sections, exact order: subject_definitions, summary,
   retention_analysis, detailed_description, overall_soundscape,
   non_diegetic_music.
6. `<Picture N>` is the slot number, fixed for the whole film; every segment
   attaches the same ordered list.
