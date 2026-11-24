<#
Testes e build do gravador sem linker MSVC neste PC: tudo roda no Docker.

  .\docker-test.ps1            testes do crate `vision` (Linux, release)
  .\docker-test.ps1 -Exe       o .exe do Windows por compilação cruzada (MinGW),
                               em recorder\target-win\lakaim-recorder.exe

Caches em volumes Docker (registry e target) para não recompilar tudo.
#>
param([switch] $Exe)
$ErrorActionPreference = "Continue"
$src = $PSScriptRoot
if (-not $Exe) {
  docker run --rm -v "${src}:/src" -v lakaim_rec_registry:/usr/local/cargo/registry -v lakaim_rec_target_linux:/target `
    -e CARGO_TARGET_DIR=/target -w /src rust:1 `
    sh -c "cargo test -p vision --release -- --nocapture 2>&1"
  exit $LASTEXITCODE
}
New-Item -ItemType Directory -Force (Join-Path $src "target-win") | Out-Null
docker run --rm -v "${src}:/src" -v lakaim_rec_registry:/usr/local/cargo/registry -v lakaim_rec_target_win:/target `
  -e CARGO_TARGET_DIR=/target -w /src rust:1 `
  sh -c "(command -v x86_64-w64-mingw32-gcc >/dev/null || (apt-get update -qq && apt-get install -y -qq gcc-mingw-w64-x86-64 >/dev/null)) && rustup target add x86_64-pc-windows-gnu >/dev/null 2>&1 && cargo build --release -p agent -p cli --target x86_64-pc-windows-gnu 2>&1 && cp /target/x86_64-pc-windows-gnu/release/lakaim-recorder.exe /src/target-win/ && cp /target/x86_64-pc-windows-gnu/release/aimscope.exe /src/target-win/lakaim-record-cli.exe"
exit $LASTEXITCODE
