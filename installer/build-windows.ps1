param(
    [string]$Version = $env:GITHUB_REF_NAME
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Version) { $Version = '0.1.0' }
$Version = $Version -replace '^v', ''
Push-Location $Root
try {
    npm ci --prefix frontend
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
    npm run generate --prefix frontend
    if ($LASTEXITCODE -ne 0) { throw 'Nuxt static generation failed' }

    python -m pip install -r requirements.txt -r installer/requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python build dependencies failed to install' }

    Remove-Item -Recurse -Force dist/TwentyQuestions -ErrorAction SilentlyContinue
    python -m PyInstaller --noconfirm --clean --onedir --windowed --name TwentyQuestions `
        --paths . `
        --add-data 'frontend/.output/public;frontend/.output/public' `
        --collect-all langgraph `
        --collect-all langchain_core `
        --collect-all langchain_openai `
        --collect-all openai `
        --collect-all psycopg `
        --collect-all psycopg_binary `
        --hidden-import twenty.llm `
        --hidden-import twenty.models `
        installer/launcher.py
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

    $env:APP_VERSION = $Version
    $Iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if (-not $Iscc) { throw 'Inno Setup (ISCC.exe) is required. Install it, then rerun this script.' }
    & $Iscc.Source "/DAppVersion=$Version" (Join-Path $PSScriptRoot 'windows.iss')
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed' }
    Write-Host "Built dist/TwentyQuestions-Setup-$Version.exe"
}
finally {
    Pop-Location
}
