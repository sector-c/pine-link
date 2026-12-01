# Build from a separately prepared/licensed YACardEmu source checkout.
# Run in the x64 Native Tools Command Prompt for VS 2022, using PowerShell.
param([Parameter(Mandatory=$true)][string]$Source)
$ErrorActionPreference = 'Stop'
$src = (Resolve-Path $Source).Path
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$target = Join-Path $root 'reader_socket_cobra_lifecycle.exe'
$srcCpp = @($src, (Join-Path $src 'Includes')) | Where-Object {
    (Test-Path (Join-Path $_ 'CardIo.cpp')) -and (Test-Path (Join-Path $_ 'C1231LR.cpp'))
} | Select-Object -First 1
if (-not $srcCpp) { throw 'Prepared YACardEmu source needs CardIo.cpp and C1231LR.cpp (root or Includes directory)' }
$files = @(
    (Join-Path $root 'reader_socket_cobra_lifecycle.cpp'),
    (Join-Path $srcCpp 'CardIo.cpp'),
    (Join-Path $srcCpp 'C1231LR.cpp')
)
$includes = @($src, $srcCpp, (Join-Path $src 'include'), (Join-Path $src 'Includes'),
              (Join-Path $srcCpp 'include')) | Where-Object { Test-Path $_ }
$includeFlags = @($includes | ForEach-Object { "/I$_" })
& cl.exe /nologo /std:c++17 /EHsc /O2 /MD @includeFlags @files /link Ws2_32.lib "/OUT:$target"
if ($LASTEXITCODE -ne 0) { throw 'Native C1231LR model build failed' }
Write-Output "Built $target"
