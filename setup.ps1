<#
.SYNOPSIS
  BookStory Kit — 1-click Windows installer for Antigravity, Claude Code, Codex, Gemini CLI, etc.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\setup.ps1
  powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Target Antigravity -AssetsPath "D:\bookstory-assets-v1.zip"
  powershell -ExecutionPolicy Bypass -File .\setup.ps1 -AssetsUrl "https://github.com/<org>/<repo>/releases/download/v1.0/bookstory-assets-v1.zip"
#>
param(
  [ValidateSet("All", "Antigravity", "Claude", "Codex")]
  [string]$Target = "All",
  [string]$AssetsPath = "",
  [string]$AssetsUrl = "",
  [string]$Repo = "hoangnm1802/bookstory-kit",
  [string]$ReleaseTag = "v1.0",
  [switch]$SkipWinget
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$KitRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillSrc = Join-Path $KitRoot "skills\bookstory-podcast-editor"
$HomeDir = $env:USERPROFILE
$AssetsHome = Join-Path $HomeDir ".bookstory"
$ToolsDst = Join-Path $AssetsHome "tools"
$MusicDst = Join-Path $AssetsHome "music"

Write-Host "=== BookStory Kit Setup (Target: $Target) ===" -ForegroundColor Cyan

# 1. FFmpeg full check (needs whisper filter + h264_nvenc recommended)
$needFfmpeg = $false
$ffCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ffCmd) {
  $needFfmpeg = $true
} else {
  $ffVer = (& ffmpeg -version 2>&1 | Out-String)
  if ($ffVer -notmatch "--enable-whisper") {
    Write-Host "[!] FFmpeg da cai nhung thieu --enable-whisper (can ban Gyan.FFmpeg full_build)." -ForegroundColor Yellow
    $needFfmpeg = $true
  } else {
    Write-Host "[OK] FFmpeg co san whisper filter." -ForegroundColor Green
  }
}
if ($needFfmpeg -and -not $SkipWinget) {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    Write-Host "[..] Dang cai Gyan.FFmpeg (full_build) qua winget..." -ForegroundColor Cyan
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
  } else {
    Write-Host "[!] Khong tim thay winget. Vui long cai thu cong Gyan.FFmpeg (full_build) tu https://www.gyan.dev/ffmpeg/builds/" -ForegroundColor Yellow
  }
}

# 2. Python packages
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "[LOI] Khong tim thay Python 3.10+. Vui long cai Python 3.12 (tick Add python.exe to PATH) roi chay lai."
}
Write-Host "[..] Dang cai cac thu vien Python can thiet..." -ForegroundColor Cyan
& python -m pip install --upgrade pip | Out-Null
& python -m pip install numpy scipy Pillow pillow-heif opencv-contrib-python faster-whisper onnxruntime openpyxl

# 3. Install fonts (per-user, no Admin required)
$FontSrc = Join-Path $SkillSrc "resources\fonts"
$FontDst = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Fonts"
$FontReg = "HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts"
if (Test-Path $FontSrc) {
  New-Item -ItemType Directory -Force -Path $FontDst | Out-Null
  if (-not (Test-Path $FontReg)) { New-Item -Path $FontReg -Force | Out-Null }
  $fontFiles = Get-ChildItem $FontSrc -Filter "*.ttf"
  foreach ($f in $fontFiles) {
    $dest = Join-Path $FontDst $f.Name
    Copy-Item -Path $f.FullName -Destination $dest -Force
    $regName = [System.IO.Path]::GetFileNameWithoutExtension($f.Name) + " (TrueType)"
    New-ItemProperty -Path $FontReg -Name $regName -Value $dest -PropertyType String -Force | Out-Null
  }
  Write-Host "[OK] Da cai $($fontFiles.Count) font Be Vietnam Pro & Lora (HKCU)." -ForegroundColor Green
}

# 4. External assets (tools + licensed music)
New-Item -ItemType Directory -Force -Path $AssetsHome | Out-Null
$cleanupDownloadedZip = $false
$alreadyInstalled = (
  (Test-Path (Join-Path $ToolsDst "deep-filter.exe")) -and
  (Test-Path (Join-Path $ToolsDst "ggml-large-v3-turbo-q5_0.bin")) -and
  (Test-Path (Join-Path $MusicDst "File bản quyền nhạc"))
)

if ($alreadyInstalled -and -not $AssetsPath -and -not $AssetsUrl) {
  Write-Host "[OK] Da co san tools & nhac tai $AssetsHome (bo qua buoc tai)." -ForegroundColor Green
} else {
  if (-not $AssetsPath) {
    $parentDir = Split-Path -Parent $KitRoot
    $autoZip = Join-Path $parentDir "bookstory-assets-v1.zip"
    $autoDir = Join-Path $parentDir "BookStory_Assets"
    if (Test-Path $autoDir) { $AssetsPath = $autoDir }
    elseif (Test-Path $autoZip) { $AssetsPath = $autoZip }
  }

  if ($AssetsUrl -and -not $AssetsPath) {
    $tmpZip = Join-Path $AssetsHome "bookstory-assets-v1.zip"
    Write-Host "[..] Dang tai assets tu $AssetsUrl ..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri $AssetsUrl -OutFile $tmpZip -UseBasicParsing
    $AssetsPath = $tmpZip
    $cleanupDownloadedZip = $true
  }

  if (-not $AssetsPath -and $Repo) {
    $ghCmd = Get-Command gh -ErrorAction SilentlyContinue
    $ghExe = if ($ghCmd) { $ghCmd.Source } elseif (Test-Path "C:\Program Files\GitHub CLI\gh.exe") { "C:\Program Files\GitHub CLI\gh.exe" } else { "" }
    if (-not $ghExe -and -not $SkipWinget -and (Get-Command winget -ErrorAction SilentlyContinue)) {
      Write-Host "[..] Dang cai GitHub CLI (gh) de tu dong tai assets tu Release $ReleaseTag..." -ForegroundColor Cyan
      winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
      $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
      $ghCmd = Get-Command gh -ErrorAction SilentlyContinue
      $ghExe = if ($ghCmd) { $ghCmd.Source } elseif (Test-Path "C:\Program Files\GitHub CLI\gh.exe") { "C:\Program Files\GitHub CLI\gh.exe" } else { "" }
    }

    if ($ghExe) {
      $prevPref = $ErrorActionPreference
      $ErrorActionPreference = "Continue"
      & $ghExe auth status 2>$null | Out-Null
      $ghAuthed = ($LASTEXITCODE -eq 0)
      $ErrorActionPreference = $prevPref
      if (-not $ghAuthed) {
        Write-Host "[..] Dang mo dang nhap GitHub CLI de tai Release $ReleaseTag tu repo $Repo..." -ForegroundColor Yellow
        & $ghExe auth login --hostname github.com --git-protocol https --web
        if ($LASTEXITCODE -ne 0) { throw "Dang nhap GitHub CLI that bai." }
      }
      Write-Host "[..] Dang tu dong tai bookstory-assets-v1.zip tu $Repo (Release $ReleaseTag)..." -ForegroundColor Cyan
      & $ghExe release download $ReleaseTag -R $Repo -p "bookstory-assets-v1.zip" -D $AssetsHome --clobber
      if ($LASTEXITCODE -eq 0 -and (Test-Path (Join-Path $AssetsHome "bookstory-assets-v1.zip"))) {
        $AssetsPath = Join-Path $AssetsHome "bookstory-assets-v1.zip"
        $cleanupDownloadedZip = $true
      } else {
        Write-Host "[!] gh release download khong thanh cong. Kiem tra quyen truy cap repo $Repo va tag $ReleaseTag." -ForegroundColor Yellow
      }
    } else {
      $directUrl = "https://github.com/$Repo/releases/download/$ReleaseTag/bookstory-assets-v1.zip"
      $tmpZip = Join-Path $AssetsHome "bookstory-assets-v1.zip"
      Write-Host "[..] Thu tai truc tiep tu $directUrl ..." -ForegroundColor Cyan
      try {
        Invoke-WebRequest -Uri $directUrl -OutFile $tmpZip -UseBasicParsing
        if (Test-Path $tmpZip) {
          $AssetsPath = $tmpZip
          $cleanupDownloadedZip = $true
        }
      } catch {
        Write-Host "[!] Khong tai truc tiep duoc (repo Private can cai GitHub CLI: winget install GitHub.cli)." -ForegroundColor Yellow
      }
    }
  }

  if ($AssetsPath -and (Test-Path $AssetsPath)) {
    if ((Get-Item $AssetsPath).PSIsContainer) {
      Write-Host "[..] Dang chep BookStory_Assets tu $AssetsPath ..." -ForegroundColor Cyan
      if (Test-Path (Join-Path $AssetsPath "tools")) {
        New-Item -ItemType Directory -Force -Path $ToolsDst | Out-Null
        Copy-Item -Path (Join-Path $AssetsPath "tools\*") -Destination $ToolsDst -Recurse -Force
      }
      if (Test-Path (Join-Path $AssetsPath "music")) {
        New-Item -ItemType Directory -Force -Path $MusicDst | Out-Null
        Copy-Item -Path (Join-Path $AssetsPath "music\*") -Destination $MusicDst -Recurse -Force
      }
    } elseif ($AssetsPath.ToLower().EndsWith(".zip")) {
      Write-Host "[..] Dang giai nen $AssetsPath vao $AssetsHome (bang Python zipfile)..." -ForegroundColor Cyan
      & python -c "import zipfile, sys; zf=zipfile.ZipFile(sys.argv[1]); zf.extractall(sys.argv[2]); print('Extracted', len(zf.namelist()), 'entries')" $AssetsPath $AssetsHome
      if ($LASTEXITCODE -ne 0) { throw "Giai nen assets that bai." }
      if ($cleanupDownloadedZip) {
        Remove-Item -Path $AssetsPath -Force -ErrorAction SilentlyContinue
        Write-Host "[OK] Da xoa file zip tam sau khi giai nen de tiet kiem 719 MB." -ForegroundColor Green
      }
    }
    Write-Host "[OK] Da san sang tools & nhac tai $AssetsHome" -ForegroundColor Green
  } else {
    Write-Host "[!] Chua tai duoc BookStory_Assets / bookstory-assets-v1.zip." -ForegroundColor Yellow
    Write-Host "    Cai GitHub CLI (winget install GitHub.cli) roi chay lai .\setup.ps1, hoac truyen -AssetsPath <duong-dan>." -ForegroundColor Yellow
  }
}

# 5. Copy plugin / skill to selected AI tools
$InstalledSkillDir = $SkillSrc
function Copy-TreeClean($src, $dst) {
  if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
  New-Item -ItemType Directory -Force -Path $dst | Out-Null
  & robocopy $src $dst /E /XD .git __pycache__ BookStory_Assets /XF *.pyc *.zip /NFL /NDL /NJH /NJS /NC /NS | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE): $src -> $dst" }
}

if ($Target -eq "All" -or $Target -eq "Antigravity") {
  $agPlugin = Join-Path $HomeDir ".gemini\config\plugins\bookstory"
  Copy-TreeClean $KitRoot $agPlugin
  $InstalledSkillDir = Join-Path $agPlugin "skills\bookstory-podcast-editor"
  Write-Host "[OK] Antigravity Plugin: $agPlugin" -ForegroundColor Green
}
if ($Target -eq "All" -or $Target -eq "Claude") {
  $claudeSkill = Join-Path $HomeDir ".claude\skills\bookstory-podcast-editor"
  Copy-TreeClean $SkillSrc $claudeSkill
  if ($Target -eq "Claude") { $InstalledSkillDir = $claudeSkill }
  Write-Host "[OK] Claude Code Skill: $claudeSkill" -ForegroundColor Green
}
if ($Target -eq "All" -or $Target -eq "Codex") {
  $agentsSkill = Join-Path $HomeDir ".agents\skills\bookstory-podcast-editor"
  $codexSkill = Join-Path $HomeDir ".codex\skills\bookstory-podcast-editor"
  Copy-TreeClean $SkillSrc $agentsSkill
  Copy-TreeClean $SkillSrc $codexSkill
  if ($Target -eq "Codex") { $InstalledSkillDir = $agentsSkill }
  Write-Host "[OK] Codex / Universal Skills: $agentsSkill , $codexSkill" -ForegroundColor Green
}

# 6. Persist User Environment Variables
$MusicLicensedDir = Join-Path $MusicDst "File bản quyền nhạc"
[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
[Environment]::SetEnvironmentVariable("BOOKSTORY_TOOLS_DIR", $ToolsDst, "User")
[Environment]::SetEnvironmentVariable("BOOKSTORY_MUSIC_DIR", $MusicLicensedDir, "User")
[Environment]::SetEnvironmentVariable("BOOKSTORY_SKILL_DIR", $InstalledSkillDir, "User")
$env:BOOKSTORY_TOOLS_DIR = $ToolsDst
$env:BOOKSTORY_MUSIC_DIR = $MusicLicensedDir
$env:BOOKSTORY_SKILL_DIR = $InstalledSkillDir
Write-Host "[OK] Da dat bien moi truong User: PYTHONUTF8, BOOKSTORY_TOOLS_DIR, BOOKSTORY_MUSIC_DIR, BOOKSTORY_SKILL_DIR" -ForegroundColor Green

# 7. Verification
Write-Host "`n=== KIEM TRA SAU CAI DAT ===" -ForegroundColor Cyan
& python -c "import numpy, scipy, PIL, pillow_heif, cv2, faster_whisper, onnxruntime, openpyxl; print('[OK] Python imports day du')"
& python (Join-Path $InstalledSkillDir "scripts\bookstory_brand.py") --print-spec
Write-Host ("Tools dir ($ToolsDst): " + ($(if (Test-Path (Join-Path $ToolsDst "deep-filter.exe")) { "[OK] deep-filter.exe" } else { "[THIEU] deep-filter.exe" })) + " | " + ($(if (Test-Path (Join-Path $ToolsDst "ggml-large-v3-turbo-q5_0.bin")) { "[OK] whisper model" } else { "[THIEU] whisper model" })))
Write-Host ("Music dir ($MusicLicensedDir): " + ($(if (Test-Path $MusicLicensedDir) { "[OK] co san" } else { "[THIEU] chua co" })))
Write-Host "`n[XONG] Hay mo lai terminal/ung dung AI de nhan bien moi truong va plugin/skill moi." -ForegroundColor Green
