<#
Recorder tests and build without an MSVC linker on this PC: everything runs in Docker.

  .\docker-test.ps1            tests for the `vision` crate (Linux, release)
  .\docker-test.ps1 -Exe       the Windows .exe via cross-compilation (MinGW),
                               at recorder\target-win\lakaim-recorder.exe

Caches live in Docker volumes (registry and target) so nothing is rebuilt from scratch.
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
