# BookStory Podcast Editor — Claude Code Entry

Đọc toàn bộ hướng dẫn chung tại [`AGENTS.md`](AGENTS.md) và quy trình sản xuất đầy đủ tại [`skills/bookstory-podcast-editor/SKILL.md`](skills/bookstory-podcast-editor/SKILL.md).

## Ghi chú riêng cho Claude
- **Claude Code (chạy trực tiếp trên PC):** gọi script Python trực tiếp trong `skills/bookstory-podcast-editor/scripts/` với `PYTHONUTF8=1`.
- **Claude.ai / Claude Desktop (cloud sandbox không có shell trên PC):** upload file zip tạo bởi `package_claude_skill.ps1` làm Skill, và dùng job runner `skills/bookstory-podcast-editor/scripts/tram_chay.py` đặt trong thư mục `_jobs\` cạnh các thư mục Tập.
