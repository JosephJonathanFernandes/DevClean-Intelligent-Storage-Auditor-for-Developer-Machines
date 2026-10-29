# Chocolatey install script for DevClean
#
# DevClean is a pure-Python console application published on PyPI as `devclean-cli`.
# This script installs it with pip and relies on the `python3` Chocolatey package
# (declared as a dependency in devclean.nuspec) for the Python runtime.
#
# To pack:    choco pack devclean.nuspec
# To install: choco install devclean

$ErrorActionPreference = 'Stop'
$packageName = 'devclean'
$packageVersion = '1.0.0'
$pypiPackage = 'devclean-cli'

Write-Host "Installing $packageName v$packageVersion ..." -ForegroundColor Cyan

# Verify Python is available (declared as a dependency, but be defensive).
if (!(Get-Command python -ErrorAction SilentlyContinue) -and
    !(Get-Command python3 -ErrorAction SilentlyContinue)) {
  throw "Python is required to install $packageName. Install the `python3` Chocolatey package first."
}

$pythonCmd = if (Get-Command python -ErrorAction SilentlyContinue) { 'python' } else { 'python3' }

Write-Host "Installing $pypiPackage==$packageVersion from PyPI via pip ..." -ForegroundColor Cyan
& $pythonCmd -m pip install --no-deps --upgrade "$pypiPackage==$packageVersion"

if ($LASTEXITCODE -ne 0) {
  throw "Failed to install $pypiPackage via pip."
}

# Pip installs the `devclean` console script into the Python Scripts directory,
# which is normally on PATH. Chocolatey auto-shims executables it discovers on
# PATH during install, so `devclean` should be available immediately.
Write-Host "$packageName v$packageVersion installed successfully." -ForegroundColor Green
Write-Host "Run `devclean --help` to get started." -ForegroundColor Green
