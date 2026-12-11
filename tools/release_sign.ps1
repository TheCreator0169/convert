# Release signing key for the in-app update. The key file is encrypted with a password only the maintainer types.
#   Create the key (once):   powershell -File tools\release_sign.ps1 -NewKey
#   Sign an installer:       powershell -File tools\release_sign.ps1 -Setup dist\Convert-Setup-vX.Y.Z.exe
# Signing writes <setup>.sig, to upload next to the installer. The app checks it with the public key in
# convert_win\update_check.py. A lost key or password means installed copies can no longer update by themselves.
param(
    [switch]$NewKey,
    [string]$Setup,
    [string]$KeyFile = (Join-Path $env:USERPROFILE '.convert-signing\release.key'),
    [Security.SecureString]$Password
)
$ErrorActionPreference = 'Stop'
$env:PSModulePath = "$PSHOME\Modules"  # also right when started from PowerShell 7

function ConvertTo-Plain([Security.SecureString]$Secure) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

function New-Aes([string]$Plain, [byte[]]$Salt, [byte[]]$Iv) {
    $derive = New-Object Security.Cryptography.Rfc2898DeriveBytes($Plain, $Salt, 300000,
        [Security.Cryptography.HashAlgorithmName]::SHA256)
    $aes = [Security.Cryptography.Aes]::Create()
    $aes.Key = $derive.GetBytes(32)
    $aes.IV = $Iv
    $aes
}

function New-Rsa {
    $csp = New-Object Security.Cryptography.CspParameters 24  # the provider type that can sign with SHA-256
    $rsa = New-Object Security.Cryptography.RSACryptoServiceProvider 3072, $csp
    $rsa.PersistKeyInCsp = $false
    $rsa
}

if ($NewKey) {
    if (Test-Path -LiteralPath $KeyFile) { throw "a key already exists: $KeyFile (it is never overwritten)" }
    if (-not $Password) {
        $Password = Read-Host 'New password (12 characters or more)' -AsSecureString
        $again = Read-Host 'The same password again' -AsSecureString
        if ((ConvertTo-Plain $Password) -cne (ConvertTo-Plain $again)) { throw 'the two passwords differ' }
    }
    if ((ConvertTo-Plain $Password).Length -lt 12) { throw 'the password needs 12 characters or more' }
    $rsa = New-Rsa
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $salt = New-Object byte[] 16; $random.GetBytes($salt)
    $iv = New-Object byte[] 16; $random.GetBytes($iv)
    $clear = [Text.Encoding]::UTF8.GetBytes($rsa.ToXmlString($true))
    $secret = (New-Aes (ConvertTo-Plain $Password) $salt $iv).CreateEncryptor().TransformFinalBlock($clear, 0, $clear.Length)
    New-Item -ItemType Directory -Force (Split-Path $KeyFile) | Out-Null
    [IO.File]::WriteAllBytes($KeyFile, [byte[]]($salt + $iv + $secret))
    $public = -join ($rsa.ExportParameters($false).Modulus | ForEach-Object { $_.ToString('x2') })
    [IO.File]::WriteAllText("$KeyFile.pub", $public)
    Write-Output "key written: $KeyFile  (copy this file somewhere safe)"
    Write-Output "public key (not secret): $public"
    exit 0
}

if (-not $Setup) { throw 'give -NewKey or -Setup <installer>' }
$Setup = (Resolve-Path -LiteralPath $Setup).ProviderPath
if ((Split-Path $Setup -Leaf) -notmatch '^Convert-Setup-(v\d+\.\d+\.\d+)\.exe$') { throw 'not a Convert-Setup-vX.Y.Z.exe' }
$tag = $Matches[1]
if (-not $Password) { $Password = Read-Host 'Password of the release key' -AsSecureString }
$data = [IO.File]::ReadAllBytes($KeyFile)
$rsa = New-Rsa
try {
    $aes = New-Aes (ConvertTo-Plain $Password) $data[0..15] $data[16..31]
    $clear = $aes.CreateDecryptor().TransformFinalBlock($data, 32, $data.Length - 32)
    $rsa.FromXmlString([Text.Encoding]::UTF8.GetString($clear))
} catch {
    throw 'cannot open the key: wrong password or damaged file'
}
$hash = (Get-FileHash -LiteralPath $Setup -Algorithm SHA256).Hash.ToLower()
$message = [Text.Encoding]::UTF8.GetBytes("Convert update`n$tag`n$hash`n")  # same text as update_check.message
[IO.File]::WriteAllBytes("$Setup.sig", $rsa.SignData($message, 'SHA256'))
Write-Output "signed $tag  sha256 $hash"
