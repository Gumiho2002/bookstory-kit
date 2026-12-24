# Brand Sync Contract — Claude ↔ Antigravity (12/2026)

**Why:** until Tập 2 the top-right logo badge was drawn by four different pieces of code (03, the intro renderer, the Tập 2 intro reference, `qa_ghost/fix.py`), and the docs named a red (`#C30301`) that no script used. Whichever agent re-built a graphic on its own produced a slightly different badge or Lower Third. Now there is one source and a check.

## The rules
1. **One spec:** `resources/brand_spec.json` holds every value: fonts, colours, sizes, margins, radii, the badge text `TẬP {ep}`, Lower Third layout + fade times, Title Card layout, highlight styles/positions. Change the design only here, and bump `spec_version`.
2. **One renderer:** `scripts/bookstory_brand.py` (`Brand`) is the only code that draws the logo badge, Lower Thirds and Title Card. `03_build_brand_gfx.py`, `04`/`04b`, `06`, `examples/intro_json_driven/render_intro_video.py`, `examples/intro_video_reference.py` and `qa_ghost/fix.py` all import it. Do not paste drawing code or colour numbers into new scripts.
3. **One build per episode:** `python 03_build_brand_gfx.py --config <cfg> --agent claude|antigravity` writes `_render_tmp\gfx\` + `brand_manifest.json` (spec sha256, logo sha256, names/titles/episode, sha256 of each PNG, who built it).
4. **Checked before use:** `06` calls `Brand().check_gfx()` and stops with `[DUNG] Do hoa thuong hieu khong dong bo` if the spec changed, the logo file changed, the names/titles/episode in the config differ, or a PNG was edited/redrawn outside 03. Fix = rerun 03, never edit the PNG. Manual check: `python bookstory_brand.py --check --config <cfg>`. `--skip-brand-check` exists only for emergencies.
5. **One skill folder on the PC:** both agents run the scripts from the same folder, `C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor` (Antigravity's skill path, also the default `BOOKSTORY_SKILL_DIR` of the intro scripts). When the skill is updated in Claude, copy the whole updated folder there too; when it is updated in Antigravity, re-package it for Claude. Compare `spec_version` + sha (`python bookstory_brand.py --print-spec`) on both sides.
6. **Fonts:** Be Vietnam Pro (all weights) must be installed; there is no fallback font — a missing weight stops the run instead of silently changing the look. Search order: `%BOOKSTORY_FONTS%`, `C:\Windows\Fonts`, `%LOCALAPPDATA%\Microsoft\Windows\Fonts`, `<skill>\resources\fonts`.
7. **Honorifics are enforced:** `build_lower_third` refuses a name without `Anh/Chị/Cô/Chú/Bác/GS./PGS./TS./ThS./Nhà văn/Nhà báo`.

## Verified
The module output is pixel-identical (max difference 0) to the Tập 1–2 `03_build_brand_gfx.py` for the badge, both Lower Thirds and the Title Card — the approved look did not change, only where it comes from.
