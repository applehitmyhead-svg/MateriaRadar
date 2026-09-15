<#
Install the pinned official compiler into this checkout for a Windows CI build.
Use -VerifyOnly to validate an already downloaded installer without installing it.
#>
[CmdletBinding()]
param([switch]$VerifyOnly)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$toolsDirectory = Join-Path $repositoryRoot 'build/tools'
$installerPath = Join-Path $toolsDirectory 'innosetup-6.7.3.exe'
$compilerDirectory = Join-Path $toolsDirectory 'InnoSetup6'
$compilerPath = Join-Path $compilerDirectory 'ISCC.exe'
$installerUri = 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_3/innosetup-6.7.3.exe'
$expectedSha256 = '9c73c3bae7ed48d44112a0f48e66742c00090bdb5bef71d9d3c056c66e97b732'

New-Item -ItemType Directory -Force -Path $toolsDirectory | Out-Null
if (-not (Test-Path -LiteralPath $installerPath -PathType Leaf)) {
    if ($VerifyOnly) { throw 'The pinned Inno Setup installer has not been downloaded.' }
    Invoke-WebRequest -Uri $installerUri -OutFile $installerPath
}

$actualSha256 = (Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash
if ($actualSha256 -ine $expectedSha256) {
    throw 'Inno Setup installer SHA-256 does not match the reviewed 6.7.3 release.'
}
$signature = Get-AuthenticodeSignature -LiteralPath $installerPath
if ($signature.Status -ne 'Valid' -or $null -eq $signature.SignerCertificate) {
    throw "Inno Setup installer Authenticode validation failed: $($signature.Status)"
}
$publisher = $signature.SignerCertificate.GetNameInfo(
    [System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false
)
if ($publisher -cne 'Pyrsys B.V.') {
    throw 'Inno Setup installer has an unexpected Authenticode publisher.'
}
Write-Output 'Verified official Inno Setup 6.7.3: pinned SHA-256 and Valid Pyrsys B.V. signature.'
if ($VerifyOnly) { return }

$installLog = Join-Path $toolsDirectory 'innosetup-6.7.3-install.log'
$installerArguments = @(
    '/SP-', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER',
    '/NOICONS', '/TASKS=', '/NOCLOSEAPPLICATIONS', '/NORESTARTAPPLICATIONS',
    ('/DIR="{0}"' -f $compilerDirectory), ('/LOG="{0}"' -f $installLog)
)
$installation = Start-Process -FilePath $installerPath -ArgumentList $installerArguments `
    -WindowStyle Hidden -Wait -PassThru
if ($installation.ExitCode -ne 0) {
    throw "Inno Setup compiler installation failed with exit code $($installation.ExitCode). See $installLog"
}
if (-not (Test-Path -LiteralPath $compilerPath -PathType Leaf)) {
    throw 'Verified Inno Setup installer did not produce the expected workspace ISCC.exe.'
}

# The caller passes this exact compiler to build.py, avoiding runner-global installs.
if ($env:GITHUB_ENV) {
    [System.IO.File]::AppendAllText(
        $env:GITHUB_ENV, "ISCC_PATH=$compilerPath`n", [System.Text.UTF8Encoding]::new($false)
    )
}
Write-Output "Compiler ready: $compilerPath"
