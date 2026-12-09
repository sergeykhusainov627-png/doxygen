# build-docs.ps1 — полный конвейер документации Fore через Doxygen.
#
#   .fore  --(fore2json.py)-->  fore.json  --(fore2md.py)-->  docs/generated/*.md
#                                                                    |
#                                                              doxygen Doxyfile
#                                                                    |
#                                                            build/docs/html
#
# Примеры:
#   pwsh -File build-docs.ps1
#   pwsh -File build-docs.ps1 -Source "F:\Scheduler Tasks\Fore" -Title "Планировщик задач"
#   pwsh -File build-docs.ps1 -Json "build\fore-stand.json"          # JSON со стенда

[CmdletBinding()]
param(
    [string]$Source  = "F:\Scheduler Tasks\Fore",
    [string]$Json    = "",
    [string]$MdDir   = "",
    [string]$Doxygen = "",
    [string]$Python  = "python",
    [string]$Title   = "Планировщик задач — API Fore",
    [switch]$SkipScan,
    [switch]$SkipDoxygen
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
if (-not $Json)  { $Json  = Join-Path $root "build\fore.json" }
if (-not $MdDir) { $MdDir = Join-Path $root "docs\generated" }
if (-not $Doxygen) {
    $Doxygen = Join-Path $root "tools\doxygen\doxygen.exe"
    if (-not (Test-Path $Doxygen)) { $Doxygen = "doxygen" }
}

Write-Host "== 1/3  Разбор исходников Fore ==" -ForegroundColor Cyan
if (-not $SkipScan) {
    & $Python (Join-Path $root "tools\fore2json.py") --src $Source --out $Json --title $Title
    if ($LASTEXITCODE -ne 0) { throw "fore2json.py завершился с кодом $LASTEXITCODE" }
} else {
    Write-Host "   пропущено (-SkipScan): используется $Json"
}
if (-not (Test-Path $Json)) { throw "Нет файла метаданных: $Json" }

Write-Host "== 2/3  Преобразование в Markdown ==" -ForegroundColor Cyan
& $Python (Join-Path $root "tools\fore2md.py") --json $Json --out $MdDir --title $Title
if ($LASTEXITCODE -ne 0) { throw "fore2md.py завершился с кодом $LASTEXITCODE" }

if (-not $SkipDoxygen) {
    Write-Host "== 3/3  Doxygen ==" -ForegroundColor Cyan
    Push-Location $root
    try {
        & $Doxygen Doxyfile
        if ($LASTEXITCODE -ne 0) { throw "doxygen завершился с кодом $LASTEXITCODE" }
    } finally {
        Pop-Location
    }
    $index = Join-Path $root "build\docs\html\index.html"
    Write-Host ""
    Write-Host "Готово: $index" -ForegroundColor Green
} else {
    Write-Host "Doxygen пропущен (-SkipDoxygen). Markdown: $MdDir" -ForegroundColor Yellow
}
