<#
Ships Lakaim to a Sprite: builds the front end, packs the code (only what git
knows about, plus web/dist), uploads it and runs setup.sh in there.

    .\sprite\deploy.ps1 -Sprite lakaim-joao -Connection <anthropic connector id>

The Sprite needs the "lakaim" label (that is what the connector policy allows).
#>
param(
  [Parameter(Mandatory)] [string] $Sprite,
  [Parameter(Mandatory)] [string] $Connection,
  [string] $SpriteExe = "$env:USERPROFILE\bin\sprite.exe",
  # the codes' owner: read from the LAKAIM_ACCESS_CODE user variable; the Sprite only receives the sha256
  [string] $OwnerName = "Owner",
  # by default a visitor without a code enters the shared demo account; -NoDemo turns it off
  [switch] $NoDemo
)
# "Continue": in PowerShell 5.1 a native program's stderr (sprite reports progress
# there) becomes a fatal error with "Stop". We decide by $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

Push-Location web; npm run build | Out-Null; Pop-Location
if ($LASTEXITCODE -ne 0) { throw "front-end build failed" }

# RELATIVE paths: sprite's --file splits at the first ":" and "C:" breaks it
New-Item -ItemType Directory -Force sprite/.build | Out-Null
$list = "sprite/.build/files.txt"
$tgz = "sprite/.build/lakaim.tgz"
$files = @(git ls-files --cached --others --exclude-standard) + @(Get-ChildItem web/dist -Recurse -File | ForEach-Object { (Resolve-Path -Relative $_.FullName).Substring(2) -replace '\\', '/' })
[IO.File]::WriteAllLines((Join-Path $root $list), $files) # .NET doesn't follow Set-Location
tar -czf $tgz -T $list
"package: {0} files, {1:N0} KB" -f $files.Count, ((Get-Item $tgz).Length / 1KB)

$ownerCode = [Environment]::GetEnvironmentVariable("LAKAIM_ACCESS_CODE", "User")
$ownerSha = ""
if ($ownerCode) {
  $sha = [Security.Cryptography.SHA256]::Create()
  $ownerSha = -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ownerCode.Trim())) | ForEach-Object { $_.ToString("x2") })
}
Remove-Variable ownerCode
if (-not $ownerSha) { Write-Warning "no LAKAIM_ACCESS_CODE: the Sprite comes up WITHOUT players (open)" }

# wake the Sprite before the upload: when cold it is slow and the upload times out
& $SpriteExe exec -s $Sprite -- true | Out-Null
& $SpriteExe exec -s $Sprite --file "${tgz}:/tmp/lakaim.tgz" --file "sprite/setup.sh:/tmp/lakaim-setup.sh" -- bash /tmp/lakaim-setup.sh /tmp/lakaim.tgz $Connection $ownerSha $OwnerName $(if ($NoDemo) { "0" } else { "1" })
if ($LASTEXITCODE -ne 0) { throw "setup on the Sprite failed" }
& $SpriteExe url -s $Sprite
