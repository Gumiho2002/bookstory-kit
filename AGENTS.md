# BookStory Podcast Editor — Universal Agent Instructions (v3.6)

Bộ công cụ và quy chuẩn sản xuất podcast 2 máy quay **BookStory (Alpha Books / Omega+)** từ footage 4K Sony HLG sang master 1080p Rec.709 (định dạng 3 video: *Phần 1 / Phần 2 / Phần 3*), kèm Guest Reveal Trailer và YouTube Thumbnail.

Tương thích với **mọi công cụ AI coding/agent**: Antigravity, Claude Code, Claude.ai/Desktop (qua `tram_chay.py`), OpenAI Codex, Cursor, Windsurf, Gemini CLI.

## Cài đặt tự động khi người dùng đưa 1 link repo
Khi người dùng yêu cầu cài từ `https://github.com/hoangnm1802/bookstory-kit`:
1. Clone repo (hoặc dùng thư mục hiện tại nếu đã clone): `git clone https://github.com/hoangnm1802/bookstory-kit.git`
2. Chạy `powershell -ExecutionPolicy Bypass -File .\setup.ps1` — script sẽ tự cài FFmpeg full (`--enable-whisper`), thư viện Python, font Be Vietnam Pro & Lora, **tự tải & giải nén `bookstory-assets-v1.zip` từ Release `v1.0` của `hoangnm1802/bookstory-kit`** qua `gh release download` (vào `%USERPROFILE%\.bookstory\`), đặt biến môi trường và gắn plugin/skill cho Antigravity, Claude Code, Codex.
3. Không yêu cầu người dùng tự đi tải file Release thủ công (trừ khi họ muốn dùng file local qua `-AssetsPath`).

## Nguồn quy chuẩn duy nhất (Đọc trước khi làm)
1. **Quy trình chính (v3.6):** [`skills/bookstory-podcast-editor/SKILL.md`](skills/bookstory-podcast-editor/SKILL.md)
2. **Tài liệu bắt buộc trong `skills/bookstory-podcast-editor/references/`:**
   - `editorial_standards.md` (§8 — luật biên tập v3 đã được khách duyệt)
   - `presets_and_specs.md` (audio dual-mic `-a 16` không `--pf`, màu HLG → Rec.709, NVENC `bt709`, `-16 LUFS / <= -2.0 dBTP`)
   - `brand_sync.md` (hợp đồng đồng bộ thương hiệu: `resources/brand_spec.json` + `scripts/bookstory_brand.py`)
   - `tap2_diemhang.md` (hiện trạng Tập 2 — ranh giới Phần 3 từ `43:16` / `2597s` đến `56:58` / `3418s`, chỉ dùng `C0002.MP4` + `C0005.MP4`)

## Biến môi trường chuẩn (không ghi cứng đường dẫn máy cũ)
- `PYTHONUTF8=1` (bắt buộc trên Windows để xử lý đường dẫn tiếng Việt như `Tập 1`, `File bản quyền nhạc`)
- `BOOKSTORY_TOOLS_DIR`: thư mục chứa `deep-filter.exe`, `ggml-large-v3-turbo-q5_0.bin`, `2d106det.onnx`, `face_detection_yunet_2023mar.onnx`, `rmbg14.onnx`... (mặc định `%USERPROFILE%\.bookstory\tools` hoặc `<Books Story>\BookStory_Assets\tools`)
- `BOOKSTORY_MUSIC_DIR`: thư mục `File bản quyền nhạc` chứa `Logo.wav`, `331music_piano_main-01_full.wav`, `Cinematic.wav`, `Magic Inspiration (Teaser).wav` (mặc định `%USERPROFILE%\.bookstory\music\File bản quyền nhạc` hoặc `<Books Story>\BookStory_Assets\music\File bản quyền nhạc`)
- `BOOKSTORY_SKILL_DIR`: đường dẫn tới `skills/bookstory-podcast-editor`

## Luật an toàn & chất lượng bắt buộc
- **Không tự ý bóp mặt / làm đẹp (Beauty v2):** phải hỏi người dùng trước và chỉ chạy `bookstory_beauty_v2.py` khi được yêu cầu rõ ràng.
- **Không xóa `_render_tmp\`** của tập đang dựng trước khi người dùng duyệt bản final 1080p và QA âm thanh đạt `[DAT]`.
- **Luôn đi qua vòng duyệt bắt buộc:** bản thử 10 phút `540p` → full `540p` → master `1080p`, kiểm tra loudness (`09_audio_loudness_gate.py --full`: `-16 LUFS`, `<= -2.0 dBTP`), lệch hình–tiếng `<= 0.08 s`, và nghe kiểm tra Intro / đầu Chương 1 / Outro bằng Whisper.
- **Không sửa đè `BookStory_Tap{N}_Transcript.txt`** đã biên tập tên người nói.
- **Màu sắc, font chữ, bố cục đồ họa:** chỉ lấy từ `resources/brand_spec.json` qua `bookstory_brand.py` và `bookstory_series.py` — không copy mã màu sang script mới.
- **Thumbnail mặc định:** Video dài dùng Option 3 (`--mode closeup`, không làm full-body trừ khi yêu cầu); Trailer khách mời mới dùng Layout A (`--mode trailer`, **chỉ làm 1 lần mỗi khách mới**).
