<#
.SYNOPSIS
  Dong goi skills\bookstory-podcast-editor thanh file .zip de upload len Claude.ai / Claude Desktop.
#>
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$KitRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillDir = Join-Path $KitRoot "skills\bookstory-podcast-editor"
$OutZip = Join-Path $KitRoot "bookstory-podcast-editor-claude-skill.zip"

$py = @"
import os, sys, zipfile
src, out = sys.argv[1], sys.argv[2]
if os.path.exists(out):
    os.remove(out)
count = 0
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for fn in files:
            if fn.endswith('.pyc'):
                continue
            fp = os.path.join(root, fn)
            arc = os.path.join('bookstory-podcast-editor', os.path.relpath(fp, src)).replace('\\', '/')
            zf.write(fp, arc)
            count += 1
with zipfile.ZipFile(out, 'r') as zf:
    bad = zf.testzip()
    assert bad is None, f'Corrupt zip entry: {bad}'
print(f'[OK] Da tao {out} ({count} files, {os.path.getsize(out)/1024/1024:.2f} MB)')
"@
& python -c $py $SkillDir $OutZip
if ($LASTEXITCODE -ne 0) { throw "Dong goi Claude skill that bai." }
