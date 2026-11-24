<#
Leva o Lakaim para um Sprite: compila o front, empacota o código (só o que o
git conhece, mais o web/dist), envia e roda o setup.sh lá dentro.

    .\sprite\deploy.ps1 -Sprite lakaim-joao -Connection <id do connector anthropic>

O Sprite precisa ter o label "lakaim" (é o que a política do connector libera).
#>
param(
  [Parameter(Mandatory)] [string] $Sprite,
  [Parameter(Mandatory)] [string] $Connection,
  [string] $SpriteExe = "$env:USERPROFILE\bin\sprite.exe"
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

# acorda o Sprite antes do envio: frio, ele demora e o upload estoura o tempo
& $SpriteExe exec -s $Sprite -- true | Out-Null
& $SpriteExe exec -s $Sprite --file "${tgz}:/tmp/lakaim.tgz" --file "sprite/setup.sh:/tmp/lakaim-setup.sh" -- bash /tmp/lakaim-setup.sh /tmp/lakaim.tgz $Connection
if ($LASTEXITCODE -ne 0) { throw "setup no Sprite falhou" }
& $SpriteExe url -s $Sprite
