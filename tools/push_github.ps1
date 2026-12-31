# PowerShell version: init git repo and push to GitHub.
# Usage:
#   powershell -ExecutionPolicy Bypass -File "<site>\tools\push_github.ps1"
#   powershell -ExecutionPolicy Bypass -File "<site>\tools\push_github.ps1" -RepoUrl "https://github.com/x-zod/zodget.git"
#
# NOTE 1: keep this file ASCII-only. Windows PowerShell 5.1 reads .ps1 as GBK
#         when there is no BOM, which corrupts UTF-8 CJK text and breaks parsing.
# NOTE 2: the global git proxy (127.0.0.1:7890) may be dead, which breaks
#         git over HTTPS while curl still works. This script clears the proxy
#         at repo level so this repo is not affected by the global setting.

param(
    [string]$RepoUrl = "",
    [string]$CommitMsg = "chore: update site data snapshot"
)

$ErrorActionPreference = "Continue"

function Find-Git {
    $cmd = Get-Command git -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        "C:\Users\$env:USERNAME\.workbuddy\binaries\PortableGit\versions\*\cmd\git.exe",
        "C:\Program Files\WorkBuddy\versions\*\resources\vendor\PortableGit\cmd\git.exe",
        "C:\Program Files\Git\cmd\git.exe",
        "C:\Program Files\Git\bin\git.exe"
    )
    foreach ($c in $candidates) {
        $hit = Get-ChildItem -Path $c -ErrorAction SilentlyContinue |
               Sort-Object FullName -Descending | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    throw "git.exe not found. Install Git for Windows or add git to PATH."
}

$script:GitExe = Find-Git

# Run git, merging stdout and stderr into one string so PowerShell does not
# render normal git progress output as a red error record.
function Run-Git {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$GitArgs)
    $out = (& $script:GitExe @GitArgs 2>&1 | Out-String)
    $code = $LASTEXITCODE
    if ($out.Trim()) { Write-Host ($out.TrimEnd()) }
    # Return the exit code through a script variable, not the pipeline,
    # so it is never mixed into captured output.
    $script:LastGitCode = $code
    return
}

function Last-GitCode { return $script:LastGitCode }

Write-Host "[git] $script:GitExe"

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root
Write-Host "[site] $root"

if (-not (Test-Path (Join-Path $root ".git"))) {
    Write-Host "[init] creating git repo"
    Run-Git init -b main | Out-Null
}

# Clear a dead global proxy at repo level (repo value overrides global).
Run-Git config http.proxy "" | Out-Null
Run-Git config https.proxy "" | Out-Null
Write-Host "[proxy] cleared at repo level (overrides global)"

# Resolve origin.
if ($RepoUrl -eq "") {
    $remoteUrl = (& $script:GitExe remote get-url origin 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $remoteUrl) { $remoteUrl = "" }
} else {
    $remoteUrl = $RepoUrl
}

if ($RepoUrl -ne "") {
    if ($remoteUrl -and $remoteUrl -notmatch "No such remote") {
        Write-Host "[remote] updating origin -> $RepoUrl"
        Run-Git remote set-url origin $RepoUrl | Out-Null
    } else {
        Write-Host "[remote] adding origin -> $RepoUrl"
        Run-Git remote add origin $RepoUrl | Out-Null
    }
    $remoteUrl = $RepoUrl
} elseif (-not $remoteUrl) {
    Write-Host "[remote] adding default origin -> git@github.com:x-zod/zodget.git"
    Run-Git remote add origin git@github.com:x-zod/zodget.git | Out-Null
    $remoteUrl = "git@github.com:x-zod/zodget.git"
} else {
    Write-Host "[remote] origin = $remoteUrl"
}

Write-Host "[add] staging files"
Run-Git add -A | Out-Null

Run-Git diff --cached --quiet | Out-Null
if ((Last-GitCode) -eq 0) {
    Write-Host "[commit] nothing to commit"
} else {
    Write-Host "[commit] $CommitMsg"
    Run-Git commit -m $CommitMsg | Out-Null
}

Write-Host ""
Write-Host "[status]"
Run-Git status -sb | Out-Null
Run-Git log --oneline -3 | Out-Null

if ($remoteUrl -ne "") {
    Write-Host ""
    Write-Host "[push] pushing to origin main"
    # git push writes progress to stderr. Running it through cmd /c keeps
    # PowerShell from wrapping that normal output in a red error record.
    $pushOut = (& cmd /c "`"$script:GitExe`" push -u origin main 2>&1" | Out-String)
    $script:LastGitCode = $LASTEXITCODE
    if ($pushOut.Trim()) { Write-Host ($pushOut.TrimEnd()) }
    if ((Last-GitCode) -ne 0) {
        Write-Host ""
        Write-Host "PUSH FAILED. Check in this order:"
        Write-Host ""
        Write-Host "  1) Repo must exist first."
        Write-Host "     Open https://github.com/new , name it 'zodget' , Public ,"
        Write-Host "     and do NOT tick 'Add a README'."
        Write-Host ""
        Write-Host "  2) SSH public key must be registered (only for SSH remotes)."
        Write-Host "     Open https://github.com/settings/ssh/keys , New SSH key , paste this:"
        Write-Host ""
        $pub = Join-Path $env:USERPROFILE ".ssh\id_ed25519.pub"
        if (Test-Path $pub) { Write-Host "       $((Get-Content $pub -Raw).Trim())" }
        Write-Host ""
        Write-Host "  3) Then re-run this script."
        exit 1
    }
    Write-Host "[ok] push complete"
    Write-Host ""
    Write-Host "Next: GitHub repo -> Settings -> Pages -> Source -> main branch / root"
}
