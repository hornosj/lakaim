<#
Leva o Lakaim para um Sprite: compila o front, empacota o código (só o que o
git conhece, mais o web/dist), envia e roda o setup.sh lá dentro.

    .\sprite\deploy.ps1 -Sprite lakaim-joao -Connection <id do connector anthropic>

O Sprite precisa ter o label "lakaim" (é o que a política do connector libera).
#>
param(
  [Parameter(Mandatory)] [string] $Sprite,
  [Parameter(Mandatory)] [string] $Connection,
  [string] $SpriteExe = "$env:USERPROFILE\bin\sprite.exe",
  # o dono dos códigos: lido da variável de usuário LAKAIM_ACCESS_CODE; o Sprite recebe só o sha256
  [string] $OwnerName = "Dono",
  # by default a visitor without a code enters the shared demo account; -NoDemo turns it off
  [switch] $NoDemo
)
# "Continue": no PowerShell 5.1 o stderr de um programa nativo (o sprite manda
# progresso por lá) vira erro fatal com "Stop". Decidimos pelo $LASTEXITCODE.
$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

Push-Location web; npm run build | Out-Null; Pop-Location
if ($LASTEXITCODE -ne 0) { throw "build do front falhou" }

# caminhos RELATIVOS: o --file do sprite corta no primeiro ":" e o "C:" quebra
New-Item -ItemType Directory -Force sprite/.build | Out-Null
$list = "sprite/.build/files.txt"
$tgz = "sprite/.build/lakaim.tgz"
$files = @(git ls-files --cached --others --exclude-standard) + @(Get-ChildItem web/dist -Recurse -File | ForEach-Object { (Resolve-Path -Relative $_.FullName).Substring(2) -replace '\\', '/' })
[IO.File]::WriteAllLines((Join-Path $root $list), $files) # o .NET não segue o Set-Location
tar -czf $tgz -T $list
"pacote: {0} arquivos, {1:N0} KB" -f $files.Count, ((Get-Item $tgz).Length / 1KB)

$ownerCode = [Environment]::GetEnvironmentVariable("LAKAIM_ACCESS_CODE", "User")
$ownerSha = ""
if ($ownerCode) {
  $sha = [Security.Cryptography.SHA256]::Create()
  $ownerSha = -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ownerCode.Trim())) | ForEach-Object { $_.ToString("x2") })
}
Remove-Variable ownerCode
if (-not $ownerSha) { Write-Warning "sem LAKAIM_ACCESS_CODE: o Sprite sobe SEM jogadores (aberto)" }

# acorda o Sprite antes do envio: frio, ele demora e o upload estoura o tempo
& $SpriteExe exec -s $Sprite -- true | Out-Null
& $SpriteExe exec -s $Sprite --file "${tgz}:/tmp/lakaim.tgz" --file "sprite/setup.sh:/tmp/lakaim-setup.sh" -- bash /tmp/lakaim-setup.sh /tmp/lakaim.tgz $Connection $ownerSha $OwnerName $(if ($NoDemo) { "0" } else { "1" })
if ($LASTEXITCODE -ne 0) { throw "setup no Sprite falhou" }
& $SpriteExe url -s $Sprite
