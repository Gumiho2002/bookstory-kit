# BookStory Kit — Bộ quy chuẩn & công cụ dựng Podcast (v3.6)

Một repo duy nhất dùng được trên **mọi công cụ AI**: **Antigravity**, **Claude Code**, **Claude.ai / Claude Desktop**, **OpenAI Codex**, **Cursor**, **Windsurf**, **Gemini CLI**.

Toàn bộ "bộ não" dựng phim (quy tắc biên tập đã được khách duyệt, script tự động, đồ họa thương hiệu, font chữ, template JSON) nằm tại nguồn duy nhất [`skills/bookstory-podcast-editor/`](skills/bookstory-podcast-editor/).

---

## ⚡ Cài tự động chỉ bằng 1 link duy nhất (Khuyên dùng)

Người nhận **KHÔNG cần tự tải thủ công file Release `v1.0` riêng!** Chỉ cần dán đúng câu này vào **Antigravity / Claude Code / Codex / Cursor**:

> **"Cài giúp mình trọn bộ BookStory từ link này: `https://github.com/hoangnm1802/bookstory-kit`"**

Khi AI chạy `git clone` rồi chạy `setup.ps1`, script sẽ **tự động**:
1. Tải & giải nén gói `bookstory-assets-v1.zip` (AI models, `deep-filter.exe`, nhạc bản quyền & SFX) từ **Release `v1.0`** của chính repo này thông qua `gh release download` *(tự cài GitHub CLI nếu máy chưa có và mở đăng nhập 1 lần)*.
2. Cài FFmpeg full (`--enable-whisper`), thư viện Python, toàn bộ font **Be Vietnam Pro & Lora**.
3. Đặt biến môi trường và gắn sẵn plugin/skill vào **Antigravity, Claude Code và Codex**.

```powershell
git clone https://github.com/hoangnm1802/bookstory-kit.git
cd bookstory-kit
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

*(Vì sao tách file nặng sang Releases của cùng repo? GitHub chặn mọi file > 100 MB trong Git commit thường, còn GitHub Releases chứa tới 2 GB/file không tốn quota Git LFS — và `setup.ps1` đã tự nối 2 phần lại thành 1 lệnh cài duy nhất.)*

---

## 1. Cấu trúc bộ bàn giao gồm 3 phần

| Phần | Nằm ở đâu? | Nội dung |
|---|---|---|
| **1. Repo này (`bookstory-kit`)** | GitHub **Private repo** (~8–10 MB) | `SKILL.md` v3.6, `references/`, `scripts/` (đã bỏ đường dẫn cứng), `examples/`, logo, `brand_spec.json`, font Be Vietnam Pro & Lora, YuNet, `setup.ps1`, manifest đa AI. |
| **2. Gói tài sản nặng (`bookstory-assets-v1.zip`)** | **GitHub Releases** của repo (hoặc Google Drive nội bộ, ~800 MB) | `tools/` (`deep-filter.exe`, `ggml-large-v3-turbo-q5_0.bin`, `2d106det.onnx`, `rmbg14.onnx`...) + `music/` (`File bản quyền nhạc` + `4_Nhac_va_hieu_ung`). |
| **3. Thư mục từng Tập (`Tập 1..5`)** | Ổ cứng rời / NAS | Footage 4K Sony, tư liệu khách mời, `Book Story_Kịch bản dựng.xlsx`, transcript/SRT, sản phẩm & thumbnail mẫu, và `Tập 2\_render_tmp\` (đang làm dở Phần 3). |

---

## 2. Cách đẩy lên GitHub Private (Dành cho người bàn giao)

```powershell
# Cài Git nếu máy chưa có: winget install Git.Git
cd "D:\Alpha Books\Footage\Books Story\bookstory-kit"
git init
git add .
git commit -m "BookStory Kit v3.6"
git branch -M main
git remote add origin https://github.com/<tai-khoan-hoac-org>/bookstory-kit.git
git push -u origin main
```

Sau đó vào tab **Releases → Create a new release** (tag `v1.0`) trên GitHub và đính kèm file **`bookstory-assets-v1.zip`** (tạo sẵn bên ngoài repo).

---

## 3. Cách cài trên máy mới (Dành cho người nhận — 3 bước)

1. Tải repo này về máy (bằng `git clone` hoặc **Code → Download ZIP**), đặt `bookstory-assets-v1.zip` (hoặc thư mục `BookStory_Assets`) cạnh thư mục repo (hoặc truyền đường dẫn qua `-AssetsPath`).
2. Mở PowerShell tại thư mục `bookstory-kit` và chạy:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup.ps1
   ```
   Script sẽ tự động:
   - Cài **FFmpeg full** (`Gyan.FFmpeg` có bật `--enable-whisper`) nếu chưa có.
   - Cài các gói Python (`numpy`, `scipy`, `Pillow`, `pillow-heif`, `opencv-contrib-python`, `faster-whisper`, `onnxruntime`, `openpyxl`).
   - Cài toàn bộ font **Be Vietnam Pro** (đủ weights) & **Lora** vào máy (không cần quyền Admin).
   - Giải nén `tools/` và `music/` vào `%USERPROFILE%\.bookstory\`.
   - Đặt biến môi trường User: `PYTHONUTF8=1`, `BOOKSTORY_TOOLS_DIR`, `BOOKSTORY_MUSIC_DIR`, `BOOKSTORY_SKILL_DIR`.
   - Gắn plugin/skill vào **Antigravity** (`~/.gemini/config/plugins/bookstory`), **Claude Code** (`~/.claude/skills/bookstory-podcast-editor`), **Codex / Universal** (`~/.agents/skills/` & `~/.codex/skills/`).
   - *(Tuỳ chọn)* Có thể chọn riêng tool: `.\setup.ps1 -Target Antigravity` (hoặc `Claude`, `Codex`), hoặc tải tự động assets từ Releases: `.\setup.ps1 -AssetsUrl "<link-release-zip>"`.
3. Chia sẻ quyền truy cập Online:
   - Google Sheet **"Book Story_Kịch bản dựng"**
   - Google Drive chứa tư liệu khách mời & thư mục giao sản phẩm.
   - Đăng nhập plugin `gdrive` và `gsheets` trong Antigravity (nếu dùng Antigravity).

---

## 4. Dùng với từng công cụ AI

| Công cụ AI | Cách dùng |
|---|---|
| **Antigravity** | Tự nhận diện plugin `bookstory` sau khi chạy `setup.ps1` (hoặc mở repo này trực tiếp). |
| **Claude Code** | Mở thư mục repo (tự đọc `CLAUDE.md` → `AGENTS.md`) hoặc gọi skill `bookstory-podcast-editor` đã cài sẵn. |
| **Claude.ai / Claude Desktop** | Chạy `.\package_claude_skill.ps1` → upload `bookstory-podcast-editor-claude-skill.zip` làm Skill; trên PC chạy `python skills\bookstory-podcast-editor\scripts\tram_chay.py` trong thư mục `_jobs\`. |
| **OpenAI Codex CLI** | Tự đọc `AGENTS.md` và skill tại `~/.agents/skills/bookstory-podcast-editor` / `~/.codex/skills/bookstory-podcast-editor`. |
| **Cursor / Windsurf / Gemini CLI** | Mở thư mục repo — agent tự đọc `AGENTS.md` / `GEMINI.md` và `skills/bookstory-podcast-editor/SKILL.md`. |

---

## 5. Điểm bắt đầu tiếp theo (Tập 2 — Diễm Hằng Phần 3)
Chi tiết đầy đủ nằm tại [`skills/bookstory-podcast-editor/references/tap2_diemhang.md`](skills/bookstory-podcast-editor/references/tap2_diemhang.md).
- Phần 1 & Phần 2 đã bàn giao final (`Tập 2\Sản Phẩm\`).
- **Phần 3 ("Từ bản thảo đến tay độc giả"):** chạy từ **`43:16` (`2597.00s`) → `56:58` (`3418.00s`)**, chỉ dùng `C0002.MP4` + `C0005.MP4`.
- Giữ nguyên `Tập 2\_render_tmp\` (đã có audio sạch `full_master_smooth_ai_48k.wav`, `talk_map.npz`, `face_track.npz`, `whisper_ep2.jsonl`, `stills\diemhang_thumb_portrait.jpg`).

> **Câu prompt mẫu cho người mới:** *"Đọc `AGENTS.md` và `tap2_diemhang.md`, kiểm tra môi trường rồi dựng tiếp Tập 2 (Diễm Hằng) Phần 3 bản thử 10 phút 540p cho mình duyệt trước."*
