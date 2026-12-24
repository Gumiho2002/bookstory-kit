# BookStory Brand & Editorial Standards

Every episode of **BookStory** MUST satisfy all standards below before final delivery.

## 1. Program Structure & Music Policy
1. **Rapid-Fire Kinetic Intro (~20–25s):**
   - Built ONLY from the guest's strongest, punchiest standalone quotes (do NOT insert Host interruptions or slow filler).
   - Fast, tight pacing with diverse kinetic typography styles (slide-in left, right-wall crimson bar wipe, asymmetric dual-zone, center-bottom climax with dark scrim) + cinematic documentary music into the animated **BookStory** Title Card (`TẬP N | Khách mời: Anh/Chị ...`).
   - **Intro SFX (only these three):** mechanical-keyboard keystrokes for typewriter text · a mouse click for every big/crimson text reveal (incl. `TẬP N` on the Title Card) · one swoosh for the final crimson underline. No cut whooshes, keyword pops, risers or logo booms.
   - **Underline rule:** only the final crimson climax line is underlined; no other crimson keyword gets an underline.
   - **Critical Audio Rule:** Never chop the final syllable of any Intro quote! Always verify by ear that every ending word (e.g., *"lãng mạn"*) rings out completely with a clean `0.15s–0.25s` natural breath tail before cutting to the next beat.
2. **Main Interview Body (NO Background Music):**
   - Clean, uninterrupted conversational audio — **zero background music** during the main interview body.
   - **NO continuous bottom subtitles.** Text appears ONLY in the Intro and on **10–15 voice-locked dramatic highlight callouts** placed cleanly in studio wall negative space.
   - **Never leave a `.srt` next to the Full MP4 with a matching name** — VLC and most players auto-load it and the client sees "phụ đề chạy xuyên suốt video" (Tập 2). Deliver subtitles only inside `<episode_dir>\Phu de rieng\`.
3. **Warm Outro Goodbye -> Closing Logo Card (~24s Music Bed):**
   - Keep the closing wishes and mutual goodbye intact, using the **Book Spine Split-Screen** to capture both Host and Guest waving/thanking viewers together.
   - Fade in `resources/outro_music_bed_24s.wav` gently (~30% ducked) under the final ~20s of closing wishes/goodbye, then smoothly bloom up (~86%) across the final **3.52s** Closing BookStory Logo Card before resolving to silence.

## 2. Brand Graphics & Polite Lower Thirds
- **One source for every agent (12/2026):** logo bug, Lower Thirds, Title Card and highlight colours/fonts live ONLY in `resources/brand_spec.json` and are drawn ONLY by `scripts/bookstory_brand.py` (via `03_build_brand_gfx.py`). Claude and Antigravity must never redraw them with their own code; 06 refuses to render if `gfx/brand_manifest.json` does not match the spec, the names/episode in the config, or a file was edited by hand. Full contract: [brand_sync.md](./brand_sync.md).
- **Top-Right Logo Bug:** Persistent `BookStory | TẬP N` badge in the **top-right corner** throughout the episode (fades off cleanly before full Title Cards).
- **Polite Lower Thirds:**
  - Always include polite Vietnamese honorifics (**`Anh`** / **`Chị`** / **`Cô`** / **`Chú`** / **`GS.`** / **`TS.`** as appropriate) before full names — never display bare names.
  - Typography: **`Be Vietnam Pro`** — **upright Bold** for name, **Italic** for title/role, brand red accent bar `brand_red` = `#CD0A08` (the value actually rendered since Tập 1; the old note `#C30301` was never used in code).
  - Default Host: `Anh Nguyễn Cảnh Bình` / *`CTHĐQT Alpha Books và Omega+`*.
  - Trigger each Lower Third right when that person is first introduced or begins speaking.

## 3. Framing, Intrusion Prevention & Posture Compensation
- **Zero Cross-Frame Intrusion:** Crop 4K footage so neither person's hands, sleeves, notes, or table props intrude into the other camera's frame.
- **Centered & Balanced Headroom (client-approved on Tập 2):** each person's **face on the vertical centre line (≈50 %)**, top of head ≈ **5–10 %** from the top, eyes ≈ **33–36 %**. Not too tight ("không zoom cận quá") and not small/low with empty headroom ("lọt thỏm"). The same person must have the **same size and position in every camera file** (Tập 2: Host C0004 and C0005 needed different crops for the same look). Check `posture_*.jpg` of every file after any crop change.
- **Wide 2-shot (third angle / gift segment):** use the full 4K frame (`crop=3840:2160:0:0`) so heads stay clear of the top-right logo bug.
- **Mandatory Posture & Battery-Swap Check:** Long 60–70 min shoots cause subjects to lean back/slouch over time, and battery swaps (e.g., `C0002` -> `C0003`) can slightly tilt the tripod. Always inspect a full-timeline posture contact sheet (every 4–5 minutes + every camera part) and apply separate **Early / Late / Part-2 crops** so eye-line and head size stay 100% uniform from minute 0 to minute 70 AND match **1:1 horizontally** in Split-Screen!
- **Split-Screen Divider:** Always overlay `resources/overlay_split_bookspine.png` between the two 960x1080 halves.

## 3b. Shot Rhythm & Movement (client rules 12/2026 — automatic in `07_build_edl.py` + `06`)
- **Never hold one angle longer than 15–20 s** (`edit_plan.cut_rules.max_hold = [15, 20]`). 07 breaks every longer shot, in this order: (1) a true-sync listener reaction (2.0–2.4 s, listener silent), (2) a 3 s split-screen or wide shot, (3) a **punch-in** on the same camera (~12 % tighter, continuous time, so not a jump cut) where nothing else is allowed (Host-only opening, under a highlight, during a Lower Third). `edl_report.txt` prints the longest hold and lists any shot still over the cap.
- **Slow push-in on long shots:** every main-camera shot of **≥ 10 s** zooms in gradually by **5 % (10 s) → 10 % (≥ 20 s)**, linear, centred horizontally and anchored at the eyes (pivot 30 % from the top) so the head top is never cut. Rendered sub-pixel with `perspective` (no zoompan shimmer). Reactions, splits, wide and 2-shot inserts do not zoom.
- **J-cut / L-cut on every speaker change** (`cut_rules.jl`): ~60 % J-cuts (the new voice starts, the picture follows 0.28–0.52 s later) and ~40 % L-cuts (we see the next speaker 0.20–0.40 s before they speak, only if they are silent then). The Guest's first line is always a J-cut so the Host-only opening rule holds. The audio track is continuous; only the picture cut moves.
- **Fast back-and-forth → wide:** ≥ 3 speaker changes within 8 s (turns ≥ 0.6 s) → the wide camera **recorded at the same time** (`cfg.wide`, must be synced in `secondary_cameras`) or, if there is none, the split screen. The post-show 2-shot is never used here (it is not in sync). An automatic split/wide longer than the cap alternates with the current speaker (or wide ↔ split) every ~15 s.
- **Both talking at once → split screen:** overlap ≥ 0.8 s within 2 s (min 2.5 s on screen). Manual `splits` in the edit plan still work and win over highlights; automatic ones yield to highlights and Lower Thirds, and fragments < 2 s go back to the speaker.

## 4. Tight Editorial Cuts & Zero Jump-Cuts
- **Opening (Tập 2):** only the Host is on screen until the Guest speaks her/his first line — no Guest cutaway while the Host is still introducing the show.
- **Camera follows the speaker:** build the cut from the per-frame talk map (`01b_build_talk_map.py`, mic of each camera) — never from transcript timestamps alone (Tập 2 first cut showed the wrong person ~6 % of the time). Short interjections (< 1.6 s) do not switch the camera. Speaker changes use J/L-cuts (§3b).
- **Gift / handover segments (Tập 2):** after the guest finishes announcing the gift, CUT straight to the handover once the camera is stable — remove (picture and sound) the part where the operator re-frames/pulls focus and where crew walk in carrying the gift. During the handover keep the single wide centre shot; do not intercut close-ups. Find the exact stable second with `11_frames_sheet.py --step 1`.
- **Cut Cleanly:**
  - Production breaks, water breaks, camera/crew asides, battery-swap gaps.
  - Host accidental interruptions/talk-overs (preserve the Guest's complete coherent thought).
  - Isolated *"ừm / à / ờ"* fillers, stumbles/misspoken words, rambling off-topic tangents, garbled/unintelligible overlaps, and dead pauses (`>= 0.56s` trimmed cleanly to `~0.16s` natural breath).
- **Zero Jump-Cuts Rule:** NEVER splice two shots of the **same speaker** back-to-back across an edit cut. Cover every same-speaker splice with a short, verified clean reaction cutaway of the listener while keeping the speaker's audio 100% continuous underneath.

## 5. Strict Reaction Cutaway Rules (Visual Audit Mandatory!)
- **Duration Strictly `< 3.0s`:** Every reaction cutaway must be **`2.0s – 2.5s`** (never longer than 2.5s, so viewing rhythm never drags). Placed so no angle is held longer than 15–20 s (§3b); reactions added only to keep that rhythm get `rx_id ≥ 100000` (= 100000 + seconds×10, stable per position) and are reviewed/rejected exactly like the others.
- **100% Visual Inspection Required:** Extract 5x5 contact sheets of ALL scheduled reaction cutaways before rendering and manually inspect every single tile.
- **Reject & Replace ANY Reaction Showing:**
  - Drinking water or reaching toward a glass/cup/table.
  - Looking down, reading/writing notes, holding papers.
  - Eyes closed, tired expression, frowning/grimacing, head tilted away.
  - Arms crossed tightly/defensively, touching face/hair/ear, adjusting sleeves.
  - Staring blankly straight at the camera or actively talking/gesturing.
- **Listener Must Be Silent (no "giọng ma"):** a cutaway may show person X only while X is NOT audible. If X says anything inside the cutaway window — even a 0.2 s "vâng / ừ / đúng rồi" over the speaker — a bank clip of X (mouth closed, from another time) reads as a ghost voice. In those windows show X's true synchronous footage (X really saying it) or the other person instead. Verify after rendering with `scripts/qa_ghost` (Stage 8). Tập 1 needed a full post-render repair because of this.
- **Rejected reaction → back to the speaker (Tập 2 rule, replaces the old "Clean Reaction Bank"):** a reaction that fails the audit is simply removed (the speaker's own synchronous camera stays on). Footage of a person taken from ANOTHER moment (bank clip) caused 14 "giọng ma" shots on Tập 2 (person on screen with mouth closed while their own voice plays) — the client rejected it. Use a bank clip only for a cutaway that must cover a splice AND only if the talk map proves the shown person silent for the whole window; prefer the other person's true footage.
- **Listener must be silent:** schedule reactions only where the listener's mic is silent (`07_build_edl.py` checks the talk map).

## 5b. Third Angle — Wide 2-Shot Inserts (Tập 2)
- Source: the wide "cảnh giữa" the crew records after the interview ("lấy cảnh giữa để chèn"). Picture only — its audio is never mixed.
- **Must match the speaker:** while the Host speaks, insert a 2-shot piece where the Host is the one talking and the Guest is silent (and vice-versa). The talk map of that post-show footage decides it (`07_build_edl.py`). Insert only where a single person is talking in the episode audio.
- Visually reject pieces where the silent person laughs/opens the mouth (looks like talking), drinks, holds papers, where crew pass, or the framing differs from the other pieces (`07b_build_broll_clips.py` sheet → `edit_plan.broll.reject`).
- About one insert every ~4 minutes, 2.3–3.2 s each; the same piece not reused within 120 s.

## 5c. Camera Shake (Tập 2)
- An unstable tripod produced 5 hard jolts (≈2 s, 100–190 px at 4K) on the guest camera. Scan every camera with `10_scan_camera_shake.py`; `07_build_edl.py` replaces shaky guest-camera frames by a speaker-matched 2-shot or the Host's synchronous camera.

## 6. Voice-Locked Animated Kinetic Highlights (10–15 per Episode)
- Never use static fading captions or bottom subtitles for highlights.
- **Style = the Intro (client request on Tập 2):** white/italic lines typed character by character with a crimson cursor and mechanical-keyboard keystrokes; crimson big line rises from behind a mask with a mouse click; a vertical crimson accent bar grows beside the block; no underline, no pop SFX. Rendered by `04b_render_highlights_intro_style.py` (`.mkv` + `hl_XX_sfx.wav`, mixed by 06).
- **Placement:** Guest quotes on the **right** (dark wall), Host quotes on the **left** (bookshelf) — the Host's face sits right of centre in close-up, right-side text covered it. Never over face/eyes; the camera stays on the speaker for the whole highlight.
- **Mandatory Word-Level Sync Rule:** Before rendering highlights, run Whisper word/phrase timing (`max_len=14`) on each highlight window and lock **every individual line's entrance (`t_in`)** to the exact `0.04s` frame the speaker begins saying that clause, holding cleanly for **`1.0s – 1.5s` AFTER** the final word finishes. Text must NEVER appear too early or disappear before the speaker says the phrase.

## 6b. Low-Quality Preview Before the Final Render (12/2026)
- Never go straight to the 1080p master. First `06 --preview --from-min M --minutes 10 --height 540|720` (fast encode, a few minutes), then `13_preview_check.py`, which lists problems **by minute**: frames before/after every cut (`cut_sheet_XX.jpg`, inspected with Read), black frames, freezes ≥ 2 s, picture cuts off the EDL by ≥ 2 frames, audio offset ≥ 40 ms vs the cleaned voice, 3 s windows > 6 dB off the median, peaks near 0 dBFS, silences ≥ 1.2 s, wrong person on screen > 1.5 s, ghost voice in reactions. The client only watches the minutes listed.
- Then the whole episode at 540p (`--minutes 0`) + 13 again, fix, and only then the 1080p master.
- The check samples frames and measures audio: wording, expression and content still need a human skim.

## 7. Mandatory Final QA Gate (Before Delivery)
0. **Frame count per chunk** (`12_qa_final.py`): every chunk exactly the EDL frame count — a 1-frame loss per chunk made the Tập 2 picture fall 0.52 s behind the sound (same cause as the Tập 1 "picture drift").
1. **`ffprobe` Check:** Confirm `1920x1080`, `25/1 fps`, `bt709/bt709/bt709`, and `|video_dur - audio_dur| <= 0.08s`.
1b. **Lip-sync spot check by the client** at ~15', 30', 50' (audio problems grow with time — Tập 2 audio was 2 s late after every 10 minutes).
2. **Visual QA Grid:** Inspect frames from Intro, Early Host + LT, Guest + LT, Mid-Episode Voice-Locked Highlight, Late Host (minute 55+), and Closing Split-Screen (verify eye-line parity).
3. **Loudness Gate:** `scripts/09_audio_loudness_gate.py` must read **−16 ±0.7 LUFS** / ≤ −2.0 dBTP (target changed from −15.5 on 12/2026).
4. **Ghost-Voice Audit:** `scripts/qa_ghost` (audit → plan → voice → apply) — zero cutaways where the shown person's own voice is heard.
5. **Ear QA:** Listen directly to Intro (especially rapid cut endings), Intro->Opening splice, mid-episode smooth voice + highlight SFX, and the final 26s Outro goodbye + blooming music -> Closing Logo Card.

## 8. v3 — Three-Video Format & Client Rules (v3.6, 22/12/2026)
**Structure per video:** Intro (≈ 25–35 s, guest quotes from *this* part) → Ident 8 s (full logo + slogan → docks top, guest section:
"KHÁCH MỜI", plain name, roles one per line, "PHẦN N  <title>", **static portrait** plate on the right, double parchment border `42/52px` + red corner ticks, multiply-blended bottom-left ink art `resources/ident_art_book_brush_mic.jpg`, `BOOKSTORY · ALPHA BOOKS & OMEGA+` colophon) →
chapters (page-turn chapter card 5 s "CHƯƠNG 0N / title / typed subtitle / roman numeral watermark", topic bar, notes, optional archival puzzle inserts) → Outro (≈ 11–13 s teaser of the next part, intro style, italic `"TRONG PHẦN TIẾP THEO..."` + red bar in **top-left**) → end card 6 s (original centered layout: logo, "PHẦN TIẾP THEO", next title, "To be continued…", matching double frame, no photo/art, no dates).

**Wording:** "Phần 1/2/3" (never "Video 1"). Lower thirds: name only (no Anh/Chị), roles one per line — e.g. Bình: "CTHĐQT Alpha Books &
Omega+"; Minh: "Doanh nhân, họa sĩ" / "Founder Secret Gallery Hội An" / "Founder Công ty TNHH Kỹ thuật Nhật Minh".

**Cards (series spec 2026.12.6):** beige paper identical to the ident, 56×3 px red accent on top-left, soft shadow; Be Vietnam Pro only:
- Lower third: name Bold 38, roles Regular 21 (shrinks to 18 before wrapping), max 520 px, click on name, keystrokes on roles.
- Topic bar (bottom-left): "CHƯƠNG n" Bold 14 red, tracking 4 │ (2 px ink divider) │ title Medium 22.
- Notes: **single continuous sentence**, max 2 lines per fact, `*word*` = red, everything else ink, one weight (SemiBold **38 px**, never below 34 —
  wraps instead); natural wrapping with balanced lines (no premature splits or orphan words); width = free space beside the speaker (340–720 px;
  600–640 px on guest dark wall). **No quote card** (client 17/12). Shown from the moment the key words are spoken to the end of the sentence.
  Maslow pyramid ≤ 480 px. **Never show a note card where an archival insert or `ĐỒ HỌA` graphic covers the same topic** (client 22/12).
  **Never put Unicode `→` in `Be Vietnam Pro` note cards** (missing glyph renders blank — use `·` / `–`, or draw vector arrows in PIL).
  For conceptual frameworks or step-by-step processes, build a full-frame animated cream-paper graphic (`tag="ĐỒ HỌA"`) instead of plain text cards.
- Chapter card: every chapter after the first; title auto-shrinks to fit the page (Lora Bold ≤ 150 px).
- Logo bug top-right enlarged (`h=44, slogan=18, margin_right=48, margin_top=34, slogan_gap=6`), always with "Ai cũng có thể làm tác giả.";
  never the episode number. On custom canvases, always use `S.logo_split()[0]` (wordmark only) to avoid duplicating the baked-in tagline.

**Archival puzzle inserts (`scripts/bookstory_archival.py`):** opaque cream jigsaw background spanning 1920×1080 (**no blurred side ghosting**),
rounded plate frame (dynamic tight frame for single portrait photos — zero double background; diptych for paired photos), baseline-aligned
`— TƯ LIỆU | <MÔ TẢ>` (or `tag="ĐỒ HỌA"` for animated diagrams/infographics) at `20px` (`anchor="ls"`, red tag / black caption).
- **Source credit for TV/film footage (client 22/12):** pass `source_credit="Nguồn: <ĐƠN VỊ>"` (e.g. `"Nguồn: VFC"`) to draw bold crimson italic (`#CD0A08`, `24px`, matching `"TƯ LIỆU"`) centered right below the rounded plate frame.
- **Exact word-level timing & cross-cut spans:** time every insert to exact Whisper word timestamps (`faster_whisper` fed decoded 16 kHz mono float32 numpy arrays to bypass PyAV issues) — an insert may seamlessly span across an edit cut so the animation/footage finishes when the thought completes.
- **Old TV/film clips:** verify the guest's identity via end credits before cutting; crop out bottom voting banners (`crop=iw:ih*0.75:0:0`) and blurred side pillarbox edges (`86%`).
- Inspect `.HEIC` borders & rotation before build; audit Sheet vs Drive and report missing items (never invent/stock). For cuts straight into Split Screen, pad slightly, set `fade_out=0.0`, and overlay with integer frame bounds `enable='gte(n,F0)*lt(n,F1)'`; verify with a 6-frame strip.

**Per-shot Host face-centering (client 22/12):** `annotate_host_crops(e)` in `scripts/v3_build.py` + `hcrop` in `scripts/06_render_episode_master.py` automatically centers single `HOST` shots per shot from `face_track.npz` so the Host never drifts off-axis across `C0004` / `C0005`.

**Guest Reveal Trailer (`scripts/build_guest_trailer.py`):** reusable ~25 s cream-paper teaser (`#F3ECDF`, ink `#211B17`, red `#CD0A08`,
crimson `#E81812`) with 4 acts: Hook (`"BOOKSTORY  ·  KHÁCH MỜI SỐ NÀY"` / `"Tác giả số này là ai?"`) → 3 alternating visual clues →
climax quote (bottom-center ALL CAPS crimson + animated underline + swoosh) → distinct cream-paper magazine Reveal Ident.

**YouTube Thumbnails (`scripts/build_thumbnail.py`, 2 finalized templates):**
- **Long Video (Phần 1/2/3 — Option 3, `--mode closeup` default):** `1280×720`, 2× supersampled, `#181412` warm dark canvas; drop full-body unless explicitly requested (client 22/12). Use a **full natural photo** (no cutout unless asked), press watermark removed & excess top sky trimmed (`5–9%` headroom, subject centered in right `64%` zone), gentle left-edge blur + S-curve feather (if full-body is explicitly requested, extend left bokeh to exact `64%` width with light optical blur `sigma=14/12`, `radius=8` edge — never heavy fog), white+red `BookStory` wordmark, 3-tier headline (white / `#CD0A08` box / `#F4E8D1` cream), italic sub-hook, optional tilted archival Polaroid (`+6.5°`), clear bottom-right duration zone, mandatory `320×180` phone QA. For multi-part episodes (`Phần 1/2/3`), keep the exact Option 3 visual DNA while **refreshing headline, italic sub-hook, Polaroid, duration badge, and `PHẦN N` footer per part** so viewers never mistake them for duplicate uploads.
- **New-Guest Trailer (Layout A `GridRow`, `--mode trailer`, `examples/v3/thumbnail_trailer_template.json`):** created **ONLY once per new guest** (never per Phần 2/3). Warm cream paper `#F3ECDF` matching Ident/Trailer (`double parchment border 46/58px` + `#CD0A08` corner ticks), 2-column magazine grid (`2560×1440` → `1280×720`):
  - **Left column (`x=138..1462`):** `BookStory` wordmark (`S.logo_split()[0]`) + red `TRAILER` pill, muted kicker (`KHÁCH MỜI SỐ NÀY`), bold ink `TÁC GIẢ SỐ NÀY` + giant `#CD0A08` `LÀ AI?`, dark ink hook pill, `"3 GỢI Ý TRONG TRAILER"` + divider line, and a **straight horizontal row of 3 equal bordered clue cards** (`01`, `02`, `03`, `420×296`, `gap=31`, `y=978`, red corner number pills + short caption; supports image or video frame at `ss` sec). **Hard layout rule: `>= 80px` gap before portrait outer border (`1578`) — clue cards MUST NEVER touch the portrait frame.**
  - **Right column (`px=1600, py=155, pw=790, ph=1100`):** clean untouched vertical mystery silhouette portrait frame (warm charcoal/sepia exposure `R*0.44+16, G*0.38+13, B*0.35+12`, soft blur `radius=9`, radial vignette, bold cream `?` `430px` w/ dark glow, red `BẬT MÍ TRONG TRAILER` pill, white matte border + red top accent). Bottom-right kept clear for YouTube `0:25` badge; verify `320×180` phone QA.

**Intro/outro:** approved typography (white/italic typed lines with keystrokes, red_big / white_big reveals with click, crimson side bar on
right-zone quotes, signature climax line bottom-centre in ALL CAPS with an underline opening from the centre + swoosh). Music: strong
section from the first frame, one constant level, ends naturally; cuts on half-beats only when the wait ≤ 0.15 s.

**Camera & B-roll:** see SKILL.md "Camera logic". Listener shots only from the approved pool; no splits used as filler while one person talks,
no host looking down/away, no jump cuts. Split screen before every chapter card (through the guest's "Dạ/Vâng"); split when one person
interrupts the other; cut away from the host when he looks down; cut to the other person 2–3 s before a camera shake; never a listener shot of
someone drinking. Muted 2-shot B-roll must be tripod-still, speaker-matched, ≥ 3 s inside long shots, and never shown before guest intro.

**Optional retouching (NOT routine — ask first):** face slimming & beauty lift are **never** automatic; always ask the user and run only
when explicitly requested. Use **`scripts/bookstory_beauty_v2.py`** (InsightFace `2d106det.onnx` on `onnxruntime` CPU — replaces jittery 68-pt LBF
and per-frame dark-wall thresholds that flickered on hand gestures; `mediapipe` DLL is blocked by Windows App Control `WinError 4551`):
single-pass `160×90` **shot-level classification** (0.00% mid-shot flicker), 2-pass streaming offline tracking (`<200 MB` RAM, zero-phase
bidirectional Gaussian smoothing, yaw-invariant scale), normalized RBF V-line warp (98% inner-feature shield, yaw attenuation, right-side
note-card/logo protection, shot-median LED notch), ROI-localized rosy-porcelain skin/blush/lip/brow lift (`outer_lip - inner_lip` minus teeth),
and color-only right-half match on `SPLIT_SCREEN` (no warp near book spine). Tooth speck cleanup uses `clean_teeth_106` with verified `INNER_LIP`
`[65,66,62,70,69,57,60,54]` and cardinal-enamel guard. Omit `-level:v 4.1` for intermediate `2112×1188` Intro/Outro clips. Offer a companion
`*_KHONG_BOP_MAT.mp4` un-slimmed master whenever the client may want external beauty grading.

**Cuts:** clean at word boundaries; verify by listening (probe_cuts); drop hesitations ("ờm", "ừ ừ"), false starts and settling footage;
keep a ~1 s natural pause rather than a covered cut when the cover would look wrong.

**Sound:** voice −16 LUFS integrated, ≤ −2 dBTP; chain `alimiter=limit=0.77:attack=5:release=50:level=disabled` right after `acrossfade` at AAC
cut points so True Peak stays ≤ −2.0 dBTP; very quiet piano bed under chapters (−42 dB under voice, −35 dB in gaps); chapter card piano sting;
ident = logo sting + piano bed; outro music tail continues under the end card and fades.
