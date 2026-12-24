# Tập 2 — Diễm Hằng (state at 22/12/2026)

**Edit script:** Google Sheet "Book Story_Kịch bản dựng", tab "02 Diễm Hằng" (copy: `Tập 2\Book Story_Kịch bản dựng.xlsx`).
Timecodes = C0002 (master, guest camera, 61:13).
3 videos (sheet): (1) Cuốn sách của một người 8X 00:17–17:53 · (2) Từ Vàng Anh đến cây cọ 17:53–36:42 · (3) Từ bản thảo đến tay độc giả 36:42–56:58 (drop all backstage after 56:58).
Out names: `BOOKSTORY_DIEMHANG_EP01_V1.mp4` (Phần 1), next `…_EP02_V1`, `…_EP03_V1`; plans `video_plan_v1/v2/v3.json`.

**Cameras (sync_report):** guest C0002 = master (crop fixed; `crop_rules` min_t 3350 → full frame for the gift segment).
Host C0004 covers 0–1380.7, C0005 covers 1418–3673 (different crops) → **1381–1418 (23:01–23:38) no host camera**: guest only / force GUEST.
Host sits on the right of the guest frame; guest looks **right**, host looks **left** (`15_rx_pool --toward`).

**Shakes on C0002** (`shake_C0002.json`): 719.2–720.2 (small), 774.6–775.5, 22:48, 41:53, 46:07 → cut to the host 2–3 s before each.

**Raw material done once for the whole episode:** dual-mic voice `full_master_smooth_ai_48k.wav` (v3_dualmic.ok), `talk_map.npz`
(host 27 min / guest 18.5 min; labels unreliable where the host backchannels — always check vs transcript), `face_track.npz` 17–3420 s,
`whisper_ep2.jsonl` (phrase level; hallucinates on 19–60 s and 120–140 s).

**Phần 1 FINAL delivered 1080p 21/12** (`BOOKSTORY_DIEMHANG_EP01_V1.mp4`, `16:32.4` / `992.400s`, audio `992.367s`, `diff=0.033s`, `-16.0 LUFS`, `-2.3 dBTP`, `LRA 2.1 LU [DAT]`):
- Intro 25.2 s (tuixanh · mẹ phóng viên ảnh · trí tưởng tượng · bí mật · climax "MÀ LÀ GHI ÂM"), 4 chapters all with cards, outro w/ top-left italic `"TRONG PHẦN TIẾP THEO..."` (thùng thư · 200 học sinh · "KHÔNG THỂ TIN LÀ CÓ THẬT") → framed centered end card "Từ Vàng Anh đến cây cọ" (no photo/art).
- **Graphics & brand:** enlarged logo bug (`h=44, slogan=18`), Ident w/ double parchment border (`42/52px`) + red corner ticks + bottom-left ink art (`ident_art_book_brush_mic.jpg`) + static guest portrait; 8 note cards fixed to continuous flow (`max_w` 480–640 px, no premature splits/orphans).
- **Archival jigsaw inserts (opaque cream bg, `— TƯ LIỆU | <MÔ TẢ>` baseline-aligned `20px`):** 7 approved inserts from Sheet/Drive + Hà Giang / Lũng Cú insert (`arch_p3_hagiang.mp4`, exact integer frame cut `enable='gte(n,7999)*lt(n,8179)'`, `fade_out=0.0` → clean cut into Split Screen at `11:49.12` / `f=17728`, 0 solo Host flash). `8:36` paintings (`arch_p3_tranh.mp4`) updated from Google Doc (`image2.png` diptych w/ `Cung thiếu nhi .png` + `image1.png` rotated `+90°` CCW upright).
- **Editorial & retouch fixes (Beauty v2, 21/12 afternoon):** `00:48` wide 2-shot removed (Host-only before guest intro); `05:28` wide shifted to `05:34.4–05:37.6`; `15:18` slip (*"khôi phục nền kinh tế"*) cut inside `arch_p4_bst.mp4` (`9.40s` removed); `alimiter=limit=0.77:attack=5:release=50:level=disabled` after `acrossfade`. Replaced old 68-pt LBF / per-frame classifier (which flickered OFF 63f at `06:56–07:06` and 3f at `10:10–10:14` on hand waves) with **`scripts/bookstory_beauty_v2.py`** (`2d106det.onnx` 106-pt, shot-level classification 0.00% flicker, zero-phase smoothing, normalized RBF V-line `jaw_pull=0.052`, rosy-porcelain ROI lift matched to guest ref, `split_color` right half only, `teeth=813f` P1 / `1772f` P2; *optional — always ask before applying on future episodes*).
- **Reusable Guest Reveal Trailer demo delivered 21/12:** `Ban thu\BookStory_Trailer_DiemHang_Demo.mp4` (`25.0s`, `1920x1080`, `25fps`, `bt709`, `diff=0.040s`, `-16.2 LUFS`, `-2.1 dBTP [DAT]` after `alimiter=limit=0.75`), built with `scripts/build_guest_trailer.py` + `examples/v3/trailer_template.json` (same Beauty v2 `c1_ghiam_slim.mp4`, warm cream-paper palette matching Ident, `"Tác giả số này là ai?"`, 3 clues, climax underline + swoosh, distinct magazine Reveal Ident).
- **Companion 100% un-slimmed master delivered 21/12:** `BOOKSTORY_DIEMHANG_EP01_V1_KHONG_BOP_MAT.mp4` (`16:32.4` / `24810f`, `diff=0.033s`, `-16.0 LUFS`, `-2.3 dBTP [DAT]`) — raw face shape & raw color (zero warp, zero beauty), keeping all latest edits (8:36 upright paintings, 11:49.12 exact cut, 15:18 cut, top-left Outro label, P1/P2 tooth cleanup).
- **YouTube Thumbnails delivered 21/12 (Option 3, `1280×720`):** `Ban thu\Thumbnails\Thumb_Opt3_DiemHang_Final.png` (close-up, full photo w/ `DANTRI` removed, centered in right 64% zone, blurred left edge) & `Ban thu\Thumbnails\Thumb_Opt3_DiemHang_FullBody.png` (full seated body, `DANTRI` inpainted, light optical left bokeh extension `sigma=14/12` / `radius=8` matching close-up width). Template packaged at `scripts/build_thumbnail.py` + `examples/v3/thumbnail_template.json`.
- **New-Guest Trailer Thumbnail finalized 22/12 (Layout A `GridRow`, `1280×720` — v3.6):** `Ban thu\Thumbnails\Thumb_Trailer_DiemHang_Final.png` (+ `Thumb_Trailer_Final_QA.png`, `0:25` phone QA), created **only once per new guest** via `scripts/build_thumbnail.py --mode trailer --config examples/v3/thumbnail_trailer_template.json` (warm cream paper `#F3ECDF`, 3 horizontal clue cards `01 Nhật Ký Vàng Anh · 02 Lớp học 200 HS · 03 Ghi âm 5 năm @ 16.0s` with `116px` gap before the untouched mystery silhouette portrait border).
- Phần 1 chapter 4 starts on the guest's answer 740.8 (host question moved into chapter 3 end, split 737.8–740.35).

**For Phần 2 (from the sheet):** chapters Nhật ký Vàng Anh 17:53–22:06 → card "Từ diễn viên đến họa sĩ" → Hội họa và Malena
22:06–27:10 (23:01–23:38 no host camera; rút 26:14–27:10 còn ~0:35) → card "Quay lại cuốn sách" → Vì sao là tiểu thuyết 27:10–36:42
(rút 30:17–33:04 còn ~1:40; rút 34:50–36:42 còn ~1:15; text graphics with the titles the host names, no book covers). Every chapter gets a
card (the first chapter's card follows the ident only if the client asks — Phần 1 had none).
Intro: 1 line each from 19:37–20:05 · 20:22–20:30 · 25:28–25:39 · 29:40–29:53 (transcript mislabels the speaker, listen) · 34:43–34:50.
Phần 1's outro already teased thùng thư / 200 học sinh / "không thể tin là có thật" — reuse is fine.
Outro (teaser of Phần 3): 1 line from 41:58–42:20 · 49:51–50:11; end card "Từ bản thảo đến tay độc giả".

**Phần 2 FINAL delivered 22/12** (`BOOKSTORY_DIEMHANG_EP02_V1.mp4`, `23:02.56` / `1382.560s`, audio `1382.549s`, `v-a 0.011s`, `-16.0 LUFS`, `-3.6 dBTP`, `LRA 2.1 LU [DAT]`, `2.18 GB`, **100% un-slimmed / không bóp mặt**):
- Intro `intro_v2.mp4` (`23.04s`, 8 raw quote clips re-encoded un-slimmed at `2112×1188`, `q1_svd` `in=2.76` clean start on *"Em đã từng đứng trên sân khấu..."*), Ident `8.00s` (`stills\diemhang_ident.jpg`), Outro `outro_v2.mp4` (`13.12s`, top-left italic `"TRONG PHẦN TIẾP THEO..."`), End Card `6.00s` (*"Từ bản thảo đến tay độc giả"*).
- **Per-shot Host face-centering:** `annotate_host_crops(e)` in `scripts/v3_build.py` + `hcrop` in `scripts/06_render_episode_master.py` centers single `HOST` shots across `C0004` (`x0 ∈ [1040, 1480]`) and `C0005` (`x0 ∈ [960, 1480]`).
- **4 chapters (extended per client request through *Trục xuyên suốt* and *Công nghệ viết* up to `43:16` / `2597.00s` master):**
  1. *Nhật ký Vàng Anh* (`1074.5–1351.75`, splits `[1269.8, 1278.4]`, `[1348.75, 1351.75]`).
  2. *Từ diễn viên đến họa sĩ* (`1354.3–1659.32`, dropped *"Chị Trần Thị Trường"* `1602.48–1612.08` w/ `force_cam [1622.64, 1625.24, "GUEST"]`).
  3. *Vì sao là quyển sách* (`card_sub`: *"Từ câu chuyện có thật đến hình hài một cuốn tiểu thuyết"*, `1659.36–2350.80`, split `[2347.5, 2350.8]`).
  4. *Công nghệ viết* (`2350.82–2597.00`, 6 trimmed segments avoiding `41:53` shake, ending on Diễm Hằng's *"Đúng rồi ạ"* in Split `[2592.5, 2597.0]` → Outro).
- **8 archival & animated graphic inserts (zero overlapping note cards — redundant notes for NKVA, thùng thư, 10 bài học, 200 học sinh, and *Viết sách như vẽ tranh* removed):**
  - `arch_p1_nkva.mp4` (`01:31.36–01:45.36`, `14.00s`): 4 verified Diễm Hằng scenes (no voting bar, side-bangs red-striped top confirmed via end credits), crimson italic **`Nguồn: VFC`** (`#CD0A08`, `24px`) centered below frame.
  - `arch_p1_thungthu.mp4` (`03:02.36–03:10.76`, `8.40s`), `arch_p1_baogiay.mp4` (`03:42.36–03:46.36`, `4.00s`, exact integer-frame cut into Split `1269.80`, 0 leaked frames).
  - `arch_p2_tranh.mp4` (`05:34.08–05:42.08`, `8.00s`), `arch_p2_malena_class.mp4` (`07:56.68–08:06.08`, `9.40s`), `arch_p2_malena_expo.mp4` (`08:14.88–08:23.28`, `8.40s`).
  - `arch_p4_mindmap.mp4` (`20:57.80–21:15.80`, `18.00s`, `ĐỒ HỌA`): cream-paper animated Mind Map spanning seamlessly across cut `2414.76 → 2427.16`.
  - `arch_p4_vetranh.mp4` (`22:16.84–22:30.04`, `13.20s`, `ĐỒ HỌA`): animated 3-step infographic (*Phác thảo → Lên màu → Chỉnh sửa*) with pencil sketch, watercolor wash, framed artwork + crimson seal & vector arrows.
- **Thumbnail Phần 2 (close-up ONLY):** `Ban thu\Thumbnails\Thumb_Opt3_DiemHang_Phan2_Final.png` (`1280×720`, Option 3 DNA, `"TỪ 'VÀNG ANH' / ĐẾN CÂY CỌ / VÀ TIỂU THUYẾT"`, Polaroid Malena class, `DIỄM HẰNG · PHẦN 2`, `23:02`). Old `Thumb_Opt3_DiemHang_FullBody.png` deleted.
- **Cleanup completed 22/12:** `12.14 GB` of disposable Phần 2 temp/render/preview files deleted (`_render_tmp\` down to `674.8 MB`). Source portrait saved at `_render_tmp\stills\diemhang_thumb_portrait.jpg` for Phần 3 thumbnail.

**Phần 3 handoff boundary (updated 22/12):** Because Phần 2 absorbed *Trục xuyên suốt* and *Công nghệ viết / Phác thảo như vẽ tranh* up to **`43:16` (`2597.00s`)**, **Phần 3 ("Từ bản thảo đến tay độc giả") now runs `43:16` (`2597s`) → `56:58` (`3418s`)** using **ONLY `C0002.MP4` + `C0005.MP4`** (original sheet outline: Bao lâu thì có sách `43:16–45:58` → Làm sao để sách thành công `45:58–49:33`, rút `46:29–48:41` còn ~1:45 → card "Kinh phí xuất bản" → Ba hình thức xuất bản `49:33–53:46`, rút `50:11–53:28` còn ~2:25 → Lời kết và món quà `53:46–56:58`, rút `53:46–55:23` còn ~1:00; watch `C0002` shake at `46:07`, guest crop goes full frame after `55:50`). Outro = next guest (waiting for the client).
