---
name: "bookstory-podcast-editor"
description: End-to-end production pipeline for editing two-camera Vietnamese podcast episodes of the BookStory series (Alpha Books / Omega+) from 4K Sony raw footage to 1080p Rec.709 masters, now split into 3 long videos ("Phần 1/2/3") per episode, each with its own intro, guest ident, chapter cards, notes, outro and end card. Use this skill whenever the user asks to edit, sync, transcribe, clean audio, cut, add intro/outro/lower thirds/graphics, remake, or produce a new episode of BookStory or a similar two-camera talk show.
---

# BookStory Two-Camera Podcast Editor — v3.6 (12/2026, Tập 1 remake + Tập 2 Phần 1 & 2 final, Trailer + Layout A Thumb, Beauty v2 & Thumbnail)

One long recording → **3 videos** ("Phần 1", "Phần 2", "Phần 3"), cut from the edit script (kịch bản dựng).
Each video = **Intro** (beat-cut guest quotes) → **Ident** (logo → guest section) → chapters (page-turn chapter card,
topic bar, notes, optional archival puzzle inserts) → **Outro** (intro-style teaser of the next part) → **end card** ("Phần tiếp theo … / To be continued…").
Approved on Tập 1 (Phan Ngọc Minh), 14/12/2026, and Tập 2 Phần 1 final + Guest Reveal Trailer (Diễm Hằng), 17–21/12/2026; every client note is now a rule below.
Per-episode facts (cameras, shake times, where Phần 1 left off) are in [references/tap2_diemhang.md](./references/tap2_diemhang.md).

**Read first:** [references/editorial_standards.md](./references/editorial_standards.md) §8 (v3 rules, client-approved) ·
[references/presets_and_specs.md](./references/presets_and_specs.md) · [references/brand_sync.md](./references/brand_sync.md).
The older single-video workflow (Tập 2) is in [references/legacy_workflow_tap2.md](./references/legacy_workflow_tap2.md) —
its stages 1–3 (sync, transcript, dual-mic audio clean, crops/posture) are still how the raw material is prepared.

## Files
| What | Where |
|---|---|
| Builder for one video (stages gfx · tighten · edl · render · assemble) | `scripts/v3_build.py` |
| Series graphics (lower third, notes, topic bar, chapter card, ident, end card, logo bug + SFX) | `scripts/bookstory_series.py` + `resources/brand_spec.json` (`series`, `spec_version: 2026.12.6`) |
| Archival jigsaw-puzzle inserts (opaque cream bg, tight portrait frame, diptych, video-in-puzzle) | `scripts/bookstory_archival.py` |
| Reusable Guest Reveal Trailer (~25 s cream-paper 4-act teaser + distinct magazine Reveal Ident) | `scripts/build_guest_trailer.py` + `examples/v3/trailer_template.json` |
| Reusable YouTube Thumbnails (`1280×720`): Long Video Option 3 (`--mode closeup\|fullbody\|both`) & New-Guest Trailer Layout A (`--mode trailer`, once per new guest) | `scripts/build_thumbnail.py` + `examples/v3/thumbnail_template.json`, `examples/v3/thumbnail_trailer_template.json` |
| Ident bottom-left editorial ink illustration (multiply blend) | `resources/ident_art_book_brush_mic.jpg` |
| **Optional** zero-pump 106-pt Beauty v2 engine (ASK FIRST — not routine; `2d106det.onnx` V-line, ROI skin/lip glow, tooth cleanup) | `scripts/bookstory_beauty_v2.py` |
| Intro **and** outro renderer (beat grid, typewriter text, keystroke/click/swoosh SFX) | `scripts/intro_v3_render.py` |
| Quote cutter + clip prep (voice clean, dead-centre crop) | `scripts/intro_find_cuts.py`, `examples/intro_json_driven/prep_*.py` |
| Face position + head pose per camera (2 fps, YuNet) | `scripts/14_face_track.py` → `_render_tmp/face_track.npz` |
| "Good listener" windows (looks at the speaker, head still) | `scripts/15_rx_pool.py` → `PLAN.rx_pool` |
| Listen-test cut points with Whisper | `scripts/probe_cuts.py` (+ `examples/v3/probes_template.json`) |
| Unattended job runner on the user's PC | `scripts/tram_chay.py` (see "Working from the cloud") |
| Templates | `examples/v3/video_plan_template.json`, `intro_template.json`, `outro_template.json`, `quotes_template.json`; job scripts in `examples/jobs/` |
| Renderer / EDL engine (still used underneath) | `06_render_episode_master.py`, `07_build_edl.py`, `01b_build_talk_map.py`, `02_clean_audio_smooth.py` |
| Fonts | `resources/fonts` — **Be Vietnam Pro family** (all weights + italics) for all cards; Lora only on chapter card / ident titles |

## Working from the cloud (no shell on the PC) — use the job runner
Footage (50 GB/camera), GPU and Whisper live on the user's Windows PC; a cloud session can only read/write files there.
1. Once per session the user runs `cd "D:\Alpha Books\Footage\Books Story\_jobs"; python tram_chay.py` and leaves the window open
   (don't click inside it; Esc resumes; Ctrl+C stops).
2. Claude writes a self-contained `*.py` job into `_jobs\` (env `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1` — Windows pipes break on "Tập 1"
   otherwise) → the runner executes it, logs to `_jobs\logs\<job>.log`, moves it to `done\` / `fail\`, heartbeat `_alive.txt`.
3. Claude polls the log, stages outputs (≤ 400 MB) and QA's them itself before reporting. Never ask the user to type commands
   while the runner is open.
4. Before committing to a PC file, stage it first and commit with `expectedMtimeMs` (jobs rewrite the plan, e.g. intro durations).
5. The runner runs jobs one at a time, oldest first, and a queued job can still be edited until it starts. Make every job **edit the plan
   itself at its start** (not a plan committed while another job is rendering), then build. After the user's notes, put all fixes in one job.
6. The PC's OpenCV is `opencv-python-headless` (no `cv2.face`) → `prep_and_slim_clips.py` fails. Run it with
   `PYTHONPATH=_jobs\_pylib\cv2contrib` (private `opencv-contrib-python==4.14.0.94`, installed with `pip --target`); never change the global Python.
7. The 540p review file (100–170 MB) can be staged and QA'd in the cloud (ffmpeg energy per 20–50 ms around every cut, frames at every shot,
   output→master mapping from `edl_<tag>_p*.json` + the `_moc.txt` timeline). The 1080p master (≈1.5 GB) is QA'd by a job on the PC.

## Pipeline per episode
**A. Raw material (once per episode)** — legacy stages 1–3: `01` sync + Whisper, `01b` talk map (check host/guest minutes — Tập 1
needed a host-peak fix), `02 --mode dual` audio, crops from 4K stills in `episode_config.json`. Then:
- `14_face_track.py --ranges <master ranges of all 3 videos + outro sources>` (~30 min for a whole episode) → `15_rx_pool.py --who HOST`
  **and** `--who GUEST` (set `--toward` = side where the other person sits). Make a contact sheet of every pool window and drop by eye the ones
  where that person talks, gestures, holds papers, drinks, looks down or away; keep the drop list in the job (the pool is regenerated).
- `10_scan_camera_shake.py` once per camera that can shake (`shake_<cam>.json`); list every shake inside each video (see Camera logic).
- `04 --scan-timing` once for phrase timings (`hl_timing/*.jsonl`); word timing when needed with the ffmpeg whisper filter `max_len=1`.

**B. Plan each video** (`_render_tmp/video_plan_v<N>.json`, from the template). The edit script is the Google Sheet
"Book Story_Kịch bản dựng" (one tab per episode, e.g. "02 Diễm Hằng"; the client may also drop an .xlsx copy in the episode folder) —
read the tab with openpyxl from the Drive export; timecodes are on the master camera.
- `parts[]` = chapters: `segments` (master seconds, from the edit script), `title`, `card_sub`, `notes` (`t`, `dur`, `who`, `kind` fact/maslow — **no quote kind**,
  `lines` with `*red*` highlights), `lower_thirds` (Phần 1 only), optional `splits`, `force_cam`, `keep_pauses`, `exact`, `punch`.
- `graphics`: host/guest **names without Anh/Chị**, roles one per line (short ones may share a line); `ident_name` = plain name.
- `intro` / `outro_file` (mp4/wav/dur written by the job), `end_card` {label "PHẦN TIẾP THEO", title}, `stings`, `tighten`, `rx_pool`.
- Intro quotes from inside that video (edit script) → `quotes_v<N>.json` → `intro_v<N>.json`; outro = 3–4 short punchy quotes of the next part
  → `outro_v<N>.json` (same renderer, own music, `end_at` at a strong ending, `tail` under the end card).

- **Every chapter after the first gets a chapter card**, even when the edit script forgets the "Chuyển phần" row (client 17/12).
- "Rút còn ~X" in the edit script: shorten the host's monologue by whole sentences so the joins still read as one thought (e.g. drop a
  side-story, keep the conclusion); never leave a dangling connective ("thì…", "nhưng…") at a join.

**C. Build** (one job): `intro_find_cuts` (intro+outro quotes together) → `prep_intro_audio` → `prep_and_slim_clips` → `intro_v3_render` ×2
(write durations into the plan) → `v3_build --stage gfx` → `tighten` → `edl` → `render --preview --minutes 10 --height 540` → `assemble --preview`.

**D. Review loop (mandatory, in this order):** 10-minute 540p → client notes → full 540p (`--minutes 0`) → client notes → final 1080p
(`render` + `assemble` without `--preview`). After every render Claude checks: duration, −16 LUFS / ≤ −2 dBTP, v–a ≤ 0.08 s,
jump-cut list (0 except intentional), contact sheet of **every** split and every listener shot, every note card on its frame,
and a **Whisper listen-back of the intro, first 15 s of chapter 1 and the outro** on the rendered file.
Also check every shot against the transcript: talk-map labels are wrong where the host backchannels a lot — flag any ≥ 3 s window where the
person on screen is silent and the other talks, read the transcript there, and fix with `force_cam`. Hand the client a **timestamp table**
(mốc → what changed) with every new version, recomputed from the new `_moc.txt` (cards shift later times).

**E. Late material — Archival inserts & Wide 2-shot B-roll**
- **Ident photo:** `gfx --only ident` + `assemble` (~10–15 min).
- **Archival inserts (`scripts/bookstory_archival.py`):** use the opaque cream jigsaw-puzzle background spanning full 1920×1080 (**no blurred side ghosting**), rounded plate frame, enlarged top-right logo (`S.logo_split()[0]`), and centered baseline-aligned caption `— TƯ LIỆU | <MÔ TẢ>` (or `tag="ĐỒ HỌA"` for animated diagrams/infographics; `20px`, `anchor="ls"`, red tag, black description). **Never show podcast notes or topic bar overlapping archival/graphic segments — remove redundant note cards on topics already covered by an insert.**
  - **Source credit for TV/film footage (22/12):** pass `source_credit="Nguồn: <ĐƠN VỊ>"` (e.g. `"Nguồn: VFC"`) to `add_frame_and_caption` → centered crimson italic (`#CD0A08`, `24px`) directly below the rounded plate frame.
  - **Exact word-level timing & cross-cut spans:** lock start/end to `faster_whisper` word timestamps (always decode audio via `ffmpeg` to 16 kHz mono float32 numpy arrays to bypass PyAV `metadata_errors`). An archival or `ĐỒ HỌA` clip may span cleanly across an edit cut so the thought finishes naturally.
  - **Old TV/film clips:** verify the guest's identity via end credits; crop out bottom voting banners (`crop=iw:ih*0.75:0:0`) and blurred side pillarbox edges (`86%`).
  - **Editing notes safely:** whenever removing notes from `video_plan_v<N>.json`, delete stale `note_<p>_*.mkv` / `_sfx.wav` in `_render_tmp/v3/gfx_v<N>/` before regenerating `--stage gfx --only <key>`. For quick single-part re-splices, **keep `_render_tmp/vchunks_<tag>_p<N>/`** and re-run `06_render_episode_master.py` to re-concat clean video in seconds (`~0.1 min`).
  - Single portrait photo → **tight dynamic rounded frame** (`make_tight_portrait_slide`, zero double background). Pair related photos with `make_diptych`. Always inspect `.HEIC` borders and orientation (`rotate_ccw=90` if sideways) before rendering.
  - **Audit Sheet vs Drive first:** list every required insert and report any missing file to the user — never invent or substitute stock footage.
  - **Exact integer frame splicing:** when an archival clip ends right at a Split Screen or shot change, pad the clip slightly, set `fade_out=0.0`, and overlay using integer frame bounds `enable='gte(n,F0)*lt(n,F1)'` (never float `between(t,a,b)` with `fade_out`). Verify with a 6-frame strip across the boundary (0 leaked Host frames).
- **Wide 2-shot B-roll (muted filler):** only use tripod-still segments (no zoom/pan/shake), **muted**, **speaker-matched** (Host speaking → Host talking in 2-shot), ≥ 3 s inside long shots. Check continuity — never show a 2-shot before the guest has been introduced.
- **Audio splice safety:** after any `acrossfade` at AAC cut points, chain `alimiter=limit=0.77:attack=5:release=50:level=disabled` right after `acrossfade` so True Peak never spikes (`09_audio_loudness_gate.py --full` must read `[DAT]`).

## Optional Face Slimming & Retouching (ASK FIRST — NOT ROUTINE)
> **Rule (client 21/12/2026):** Face slimming & beauty lift are **NOT** part of the regular editing pipeline. **Always ask the user before doing it, and apply ONLY when explicitly requested.**
- **Why old 68-pt LBF / per-frame classification was retired:** per-frame dark-wall checks flickered OFF on hand gestures (`06:56–07:06`: 63f dropped → "mặt to ra rồi bé lại"); 68-pt LBF jittered ±44% on 3/4 turns; `mediapipe` DLL is blocked by Windows App Control (`WinError 4551`).
- **When explicitly requested — use `scripts/bookstory_beauty_v2.py`:** InsightFace `2d106det.onnx` (`BOOKSTORY_TOOLS_DIR`, `onnxruntime` CPU) + single-pass `160×90` **shot-level classification** (`0.00%` mid-shot flicker) + 2-pass streaming offline tracking (`<200 MB` RAM, zero-phase bidirectional Gaussian smoothing, yaw-invariant scale) + normalized RBF V-line warp (98% inner-feature shield, yaw attenuation, right-side note-card/logo protection, shot-median LED notch) + ROI-localized rosy-porcelain skin/blush/lip/brow lift (`outer_lip - inner_lip` minus teeth) + color-only right-half match on `SPLIT_SCREEN` (no warp near book spine).
- **Encoding & delivery notes:** omit `-level:v 4.1` for intermediate `2112×1188` Intro/Outro clips (NVENC rejects Level 4.1 above `1920×1080`). Chain `alimiter=limit=0.75:attack=5:release=50:level=disabled` if Trailer True Peak exceeds `-2.0 dBTP`. Offer a clean companion `*_KHONG_BOP_MAT.mp4` master when requested.
- **Tooth speck cleanup (optional / close-ups):** `clean_teeth_106` using verified `2d106` `INNER_LIP` `[65,66,62,70,69,57,60,54]` + cardinal-enamel guard.

## Camera logic (automatic, `calm_camera` in v3_build) — what the client approved
- Stay on whoever is talking; the other person's interjections < 2.5 s ("ừ", "vâng", short question) do **not** switch the camera.
- At a new piece (after a cut), the camera goes to whoever speaks first in that piece.
- Same person > 20 s → insert a 2.6 s listener shot **only from `rx_pool`** (looking at the speaker / smiling, head still). No good shot → keep
  the speaker (slow 1.0→1.06 push-in on shots ≥ 10 s). No split-screen fallback.
- **No jump cuts:** every cut inside one person's talk is covered by a listener shot (pool) or, if impossible, a split; if the client dislikes
  that cover, keep the pause instead (`keep_pauses`). No zoom toggling between pieces (that was the "giật" complaint).
- Never shorter than 2 s per shot; never A-B-A flicker < 3.2 s (a forced 2 s shot between two shots of the other person survives only if
  it is itself in `force_cam` — e.g. the host's exclamation "Ui giời ôi tuyệt vời…" stays on the host, then back to the guest).
- **Before every chapter card: split screen**, from the last ~3 s of the host's question through the guest's first "Dạ/Vâng", then the card,
  then the chapter starts on the guest's answer (client: "luôn luôn là vậy"). Cut right after that "Dạ" — no silence before the card.
- **Interruptions:** when the host cuts in before the guest has finished, use a split over the overlap so viewers see both; when the guest did
  finish, let her finish the sentence on her shot, then cut.
- **Host looks down / bows / licks lips** after speaking or while reading his notes → switch to the guest for that stretch (e.g. "Anh muốn hỏi
  thêm…" on the guest, back to the host for the rest of the question). Cut a piece's end as soon as the speaker stops — no tail of
  licking lips / looking down.
- **Long host monologue (> 20 s):** insert a short guest shot (attentive listening / reaction) — only a frame checked by eye: never drinking,
  looking down or fiddling. If none is good, keep the host.
- **Camera shake** (from `shake_<cam>.json`): cut to the other person 2–3 s before the shake and come back after it has passed.
- **Cuts inside a trimmed monologue:** cover with a few seconds of the listener (not a split); no pause or breath/syllable residue at the join.
- Split screen: both faces centred in their half, same face size (face = 24 % of half width), crop widens when someone leans
  (`annotate_split_crops`, from `face_track.npz`). Manual `splits` for moments like "both react" / the guest's question to the host.

## Cutting rules (client: "cắt sạch")
- Every segment start/end is snapped off words (`clean_ends`, talk map); hand-measured points go in `exact`.
- Intro/outro quote in/out: **probe with `probe_cuts.py`** at 0.1 s steps and pick the first/last position where Whisper hears exactly the
  wanted first/last word. Never trust phrase-level Whisper times for this. Each clip is also auto-trimmed of leading/trailing silence.
- Intro/outro never wait > 0.15 s for the beat (`max_gap`) — no silent stretches; picture may hold a little, the next voice never leaks in.
- Typed text must finish ≥ 0.15 s before its clip's voice ends.
- After the ident, chapter 1 starts on the host's first greeting word ("Xin chào quý vị…") — no laughing/settling footage.
- After a chapter card, start straight on the guest's sentence (drop false starts / "ờm… ờ" hesitations).
- Probe gotchas: strip Whisper's hallucinated tail ("Hãy subscribe cho kênh Ghiền Mì Gõ…") **before** matching the wanted last word, else
  every probe fails. "Earliest position whose first word matches" can still include the end of the previous speaker when Whisper drops it
  (Tập 2: a crew line before "Xin chào") — confirm every chapter start/end on the rendered 540p with a 20 ms energy profile (look for the
  silence gap) and move the point into the gap.
- End of the last chapter before the outro: right after the guest's last word; the other person's next breath/word must not leak in.

## Graphics (see editorial_standards §8 for exact styles)
- Beige cards = same paper as the ident, thin red accent on top, Be Vietnam Pro; never cover a person: notes measure free space beside the
  speaker from `face_track` (up to 720 px) and wrap (balanced lines, `*red*` key words, same weight); Maslow max 480 px.
- **Notes (17–22/12):** one style only — straight SemiBold 38 px with `*red*` key words (no italic quote card, no “ mark); text size never below
  34 (wraps instead). Write each note as a **single continuous sentence** that wraps naturally (no premature line splits or orphan words); `max_w`
  600–640 px on the guest dark wall, Maslow ≤ 480 px. Timing: appears when key words are **spoken** and holds until sentence end.
  **Never show a note card where an archival or `ĐỒ HỌA` insert covers the same topic.** **Never use Unicode `→` inside `Be Vietnam Pro` note cards** (missing glyph renders blank — use `·` / `–`, or draw vector arrows in PIL).
  For conceptual frameworks or step-by-step processes, build a full-frame animated cream-paper graphic (`tag="ĐỒ HỌA"`) instead of a plain text note box.
- **Per-shot Host face-centering (22/12):** `annotate_host_crops(e)` in `scripts/v3_build.py` + `hcrop` in `scripts/06_render_episode_master.py` auto-center single `HOST` shots per shot from `face_track.npz`.
- **Ident & End Card (18/12):** double parchment hairline border (`42/52px`) + red corner ticks. Ident adds multiply-blended bottom-left ink art
  (`resources/ident_art_book_brush_mic.jpg`), `BOOKSTORY · ALPHA BOOKS & OMEGA+` colophon, and a **static guest portrait (no zoom)**. End Card
  keeps the original centered layout (no guest photo, no ink art) with only the matching double frame.
- **Outro label (18/12):** italic `"TRONG PHẦN TIẾP THEO..."` + red vertical accent bar in the **top-left**.
- **Logo bug (18/12):** enlarged (`h=44, slogan=18, margin_right=48, margin_top=34, slogan_gap=6`), always with "Ai cũng có thể làm tác giả."; no
  episode number. On custom canvases (archival/trailer), use `S.logo_split()[0]` (wordmark only) so the baked-in tagline is never duplicated.
- **Guest Reveal Trailer (`scripts/build_guest_trailer.py`):** warm BookStory cream-paper palette matching Ident (`#F3ECDF`, ink `#211B17`,
  red `#CD0A08`, crimson `#E81812`), 4 acts (~25 s): Hook (`"BOOKSTORY  ·  KHÁCH MỜI SỐ NÀY"` / `"Tác giả số này là ai?"`) → 3 alternating
  visual clues (photo/muted video) → climax quote (bottom-center ALL CAPS crimson + animated red underline + swoosh SFX) → distinct cream-paper
  magazine Reveal Ident (right vertical shade band, static portrait w/ red top accent, top-left logo, CTA).
- **YouTube Thumbnails (`scripts/build_thumbnail.py`, 2 finalized templates):**
  - **Long Video (Phần 1/2/3 — approved Option 3, `--mode closeup` default):** drop full-body unless explicitly requested (22/12). `1280×720` PNG (2× supersampled from `2560×1440`), warm dark canvas `#181412`, **full natural photo** (no harsh cutout unless asked). Crop/inpaint any press watermark & trim excess top sky (`5–9%` headroom, subject centered in right `64%` zone). Blur + S-curve feather the left edge into `#181412` (`closeup`: `radius=18`; if vertical `fullbody` is requested: extend left bokeh to exact `64%` width with **light optical blur** `sigma=14/12`, `110px` crossfade, edge `radius=8`). Left stack: white+red `BookStory` wordmark (`S.logo_split()[0]`), 3-tier headline (white ExtraBold / white Black inside `#CD0A08` box / warm cream `#F4E8D1` Black), italic sub-hook, crimson dash + footer, optional tilted Polaroid (`+6.5°`). Keep bottom-right clear for duration pill; verify `320×180` phone QA. For multi-part episodes (`Phần 1/2/3`), keep Option 3 DNA while **refreshing headline, sub-hook, Polaroid, duration badge, and `PHẦN N` footer per part**.
  - **New-Guest Trailer (approved Layout A `GridRow`, `--mode trailer`, `examples/v3/thumbnail_trailer_template.json`):** created **ONLY ONCE per new guest** (never per Phần 2/3). Warm cream paper `#F3ECDF` matching Ident/Trailer, double parchment border + red corner ticks. 2-column magazine grid: left (`x=138..1462`) = `BookStory` wordmark + red `TRAILER` pill, `KHÁCH MỜI SỐ NÀY`, `TÁC GIẢ SỐ NÀY` (ink Black) / `LÀ AI?` (giant `#CD0A08`), dark ink hook pill, `"3 GỢI Ý TRONG TRAILER"` + divider, **straight horizontal row of 3 equal bordered clue cards** (`01/02/03`, `420×296`, `gap=31`, image or video frame at `ss` sec); **strictly `>= 80px` gap before right portrait outer border (`1578`) — NEVER touch the portrait frame!** Right (`px=1600, py=155, pw=790, ph=1100`) = clean untouched vertical mystery silhouette portrait (warm charcoal/sepia blur, radial vignette, bold cream `?`, red `BẬT MÍ TRONG TRAILER` pill, white matte border + red top accent). Bottom-right kept clear for `0:25` badge; verify `320×180` phone QA.
- Chapter card titles auto-shrink to fit (long titles overflowed at 150 px). Two chapters joined without a card are cut straight (no fade).
- Text SFX: keystrokes for typed text, mouse click on reveals.
- Intro: approved style (left/right zones, crimson bar, signature climax line bottom-centre, ALL CAPS, underline); music starts on the strong
  section (`start_min`) and ends naturally at `end_at`, **one constant level** (`level` ≈ −14 dB under voice, no ducking).

## Client feedback log — Tập 1 remake (12–14/12/2026) → each item is a rule above
Video 1 first, 10-min 540p before anything else · text never covers people · red underlined = ALL CAPS · slogan always under logo ·
SFX on text · tight cuts + very quiet music bed · "Phần 1" not "Video 1" · signature climax bottom-centre · jitter = zoom toggles + micro-shots ·
lower thirds without Anh/Chị, one role per line · ident = plain name · split before a chapter card when the guest answers the host's question ·
cut right after the last word before a chapter card · no shots < 2 s · beige Be Vietnam Pro cards synced with the ident · stay on the speaker,
insert the host listening only when long · only "good" listener shots · no jump cuts · chapter tag with a clear vertical divider · notes as
full sentences with red highlights and balanced lines · intro shorter to fit the music (client picks the quotes, Claude gives reasons) ·
splits centred and equal · notes never cover people · finish the sentence before cutting · outro in intro style, beat-cut, no gaps ·
cut-points verified by listening, not by estimated timestamps.

## Client feedback log — Tập 2 Phần 1 (17/12/2026)
notes appear late enough to match the voice and hold to sentence end · every chapter gets a card, split screen + "Dạ" before each card ·
no fade-to-black between chapters · split when the host interrupts, let the guest finish otherwise · switch away when the host looks down ·
keep the host's short exclamations on the host · avoid camera-shake moments by cutting to the other person · no drinking/looking-down
listener shots · trimmed joins without pauses or dangling words · bigger, uniform note cards (quote style dropped) · cut before the
other person's voice leaks into the outro · intro ≈ 25 s accepted.

## Client feedback log — Tập 2 Phần 1 Final & Trailer (18–21/12/2026)
opaque cream jigsaw archival frame (no blurred edges) · hide notes/topic bar during archival · baseline-aligned `— TƯ LIỆU | <MÔ TẢ>`
(same 20px + `anchor="ls"`) · tight portrait frame (no double bg) · inspect `.HEIC` borders & rotation · audit Sheet vs Drive before build ·
enlarged logo bug (`h=44, slogan=18`, `S.logo_split()[0]` on custom canvases) · muted tripod-still speaker-matched 2-shot B-roll (never before
guest intro) · exact integer-frame cut into splits (`enable='gte(n,F0)*lt(n,F1)'`, `fade_out=0.0`, 6-frame strip QA) · continuous note flow
(`max_w` 600–640 px, no premature breaks/orphans) · framed Ident w/ bottom-left ink art & static portrait · framed centered End Card (no photo/art) ·
top-left italic `"TRONG PHẦN TIẾP THEO..."` on Outro · cream-paper Guest Reveal Trailer (`"Tác giả số này là ai?"`, not "tiếp theo") ·
`alimiter=limit=0.77` after `acrossfade` · **face slimming is NOT routine — always ask first and apply only when explicitly requested** ·
Beauty v2 (21/12 afternoon): retired 68-pt LBF/per-frame flicker → `bookstory_beauty_v2.py` (`2d106det.onnx` 106-pt, shot-level 0% flicker,
rosy-porcelain ROI lift matched to guest ref, omit `-level:v 4.1` on `2112×1188`, `alimiter=0.75` on Trailer, companion `*_KHONG_BOP_MAT.mp4`) ·
Thumbnail Option 3 (21/12): full natural photo (no cutout), remove press watermark & excess top sky, center subject in right `64%` zone,
gentle left-edge bokeh extension/blur (`sigma=14/12`, `radius=8` on fullbody — match closeup), tilted archival Polaroid, `320×180` phone QA.

## Client feedback log — Tập 2 Phần 2 Final & Thumbnail (22/12/2026)
- **No face slimming** unless explicitly requested (confirmed twice; Intro/Outro raw quote clips re-encoded un-slimmed at `2112×1188`).
- **Per-shot Host face-centering** (`annotate_host_crops` in `v3_build.py` + `hcrop` in `06_render_episode_master.py`).
- **Archival timing & zero note redundancy:** remove text note cards on topics already covered by archival/graphic inserts; lock every insert to exact Whisper word timestamps (NKVA from `1:31`, Malena class shifted `7:47 → 8:00`, Mind Map extended `18s` seamlessly across cut `2414.76→2427.16` until *"tấm sơ đồ lớn... bắt đầu từ đâu, mạch như nào"*).
- **TV/film credit:** add crimson italic **`Nguồn: VFC`** (`#CD0A08`, `24px`, matching `"TƯ LIỆU"`) centered below archival frame (`source_credit` param in `bookstory_archival.py`).
- **Animated `ĐỒ HỌA` infographics over plain text notes:** replaced *"Viết sách như vẽ tranh: phác thảo → lên màu → chỉnh sửa"* note card (also fixed missing `→` glyph in `Be Vietnam Pro`) with a 3-step illustrated animated graphic (`Phác thảo` pencil sketch → `Lên màu` watercolor wash → `Chỉnh sửa` framed painting + seal + vector arrows).
- **NKVA guest identification:** verified Diễm Hằng via end credits (side bangs, red-white striped top + white skirt); cropped voting bar (`ih*0.75`) and pillarbox blur (`86%`).
- **Thumbnail default:** close-up ONLY (`--mode closeup`), full-body deleted; keep Option 3 DNA while updating headline, sub-hook, Polaroid, duration badge, and `PHẦN N` footer per part.
- **Phần 3 boundary updated:** Phần 2 extended through *Trục xuyên suốt* & *Công nghệ viết* to **`43:16` (`2597.00s`)** (Split on *"Đúng rồi ạ"* → Outro); Phần 3 now starts at `43:16` (`C0002` + `C0005` only).
- **22/12 (Thumbnail Trailer Layout A — v3.6):** locked **Layout A (`GridRow`)** for all new-guest Trailer thumbnails (`--mode trailer` in `scripts/build_thumbnail.py` + `examples/v3/thumbnail_trailer_template.json`): **only once per new guest** (never per Phần 2/3), warm cream paper `#F3ECDF`, 3 equal straight horizontal bordered clue cards (`01/02/03`) with **strict `>= 80px` gap** before the untouched mystery portrait outer border (never touch portrait frame), `320×180` QA w/ `0:25` badge.
