#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$Tag = $null
$Bundle = $null
$BinDir = $null
$Component = 'llewm'
$Uninstall = $false
# Preserve the same GNU-style arguments as the shell installer. Windows
# PowerShell 5.1 does not bind double-dash options as named parameters.
for ($i = 0; $i -lt $args.Count; $i++) {
    $arg = [string]$args[$i]
    switch -Regex ($arg) {
        '^(-h|--help|-\?)$' {
            Write-Output 'Usage: install-preview.ps1 TAG [--bundle DIR] [--bin-dir DIR] [--component NAME] [--uninstall]'
            return
        }
        '^--uninstall$' { $Uninstall = $true }
        '^--(bundle|bin-dir|component)(=(.*))?$' {
            $option = $Matches[1]
            if ($Matches.ContainsKey(3)) { $value = $Matches[3] }
            else { $i++; $value = $args[$i] }
            if (!$value) { throw "Missing value for --$option" }
            switch ($option) {
                'bundle' { $Bundle = $value }
                'bin-dir' { $BinDir = $value }
                'component' { $Component = $value }
            }
        }
        default {
            if ($arg.StartsWith('-') -or $Tag) { throw "Unexpected argument: $arg" }
            $Tag = $arg
        }
    }
}
if ($Component -cnotin 'llewm','llewm-orchestrate') { throw 'Unknown component' }
if ($Tag -cnotmatch '\Av(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)-rc\.(?:0|[1-9][0-9]*)\z') {
    throw 'Expected an exact release-candidate tag.'
}
$arch = $env:PROCESSOR_ARCHITEW6432
if (!$arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
if ($arch -notin 'AMD64','ARM64') { throw "Unsupported Windows architecture: $arch" }
$target = 'windows/' + $arch.ToLowerInvariant()
if (!$BinDir) { $BinDir = Join-Path $env:LOCALAPPDATA 'Programs\Llewm\bin' }
$BinDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($BinDir)
$binary = $Component.ToLowerInvariant() + '.exe'
$destination = Join-Path $BinDir $binary
$ownership = Join-Path $BinDir ".$binary.preview-install"
$version = $Tag.Substring(1)
$name = "llewm-$version-windows-$($arch.ToLowerInvariant()).zip"
$stage = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
[void][IO.Directory]::CreateDirectory($stage)

function Get-PreviewFile([string]$Filename) {
    $path = Join-Path $stage $Filename
    if ($Bundle) {
        Copy-Item -LiteralPath (Join-Path $Bundle $Filename) -Destination $path
    } else {
        & gh release download $Tag --repo github.com/llewm/llewm --pattern $Filename --output $path
        if ($LASTEXITCODE) { throw "Download failed for $Filename" }
    }
    return $path
}

function Get-FileId([string]$Path) {
    # Compare the two file identities within the same directory, including
    # ownership markers left by older Python-based Windows installations.
    if (!('LlewmPreview.FileIdentity' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace LlewmPreview {
    public static class FileIdentity {
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GetFileInformationByHandleEx(SafeFileHandle handle,
            int infoClass, [Out] byte[] info, uint size);

        public static string Read(string path) {
            // FILE_ID_INFO contains the volume serial number and 128-bit file ID.
            byte[] info = new byte[24];
            using (var file = File.Open(path, FileMode.Open, FileAccess.Read,
                    FileShare.ReadWrite | FileShare.Delete)) {
                if (!GetFileInformationByHandleEx(file.SafeFileHandle, 18, info, (uint)info.Length))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
            }
            return BitConverter.ToString(info);
        }
    }
}
'@
    }
    return [LlewmPreview.FileIdentity]::Read($Path)
}

try {
    $manifest = Get-PreviewFile 'manifest.json'
    $digest = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash
    $response = Invoke-RestMethod -Uri "https://api.github.com/repos/llewm/llewm/attestations/sha256:$($digest.ToLowerInvariant())" -Headers @{Accept='application/vnd.github+json'} -UserAgent 'llewm-preview-installer'
    if (!$response.attestations) { throw 'No published attestation for this manifest' }
    $lines = foreach ($attestation in $response.attestations) {
        ConvertTo-Json -InputObject $attestation.bundle -Depth 100 -Compress
    }
    $bundles = Join-Path $stage 'attestations.jsonl'
    [IO.File]::WriteAllLines($bundles, [string[]]$lines, [Text.UTF8Encoding]::new($false))
    $ids = & gh attestation verify $manifest --hostname github.com --repo llewm/llewm --bundle $bundles --signer-workflow llewm/llewm/.github/workflows/signed-preview.yml --source-ref "refs/tags/$Tag" --deny-self-hosted-runners --format json --jq '.[].verificationResult.signature.certificate.sourceRepositoryIdentifier'
    if ($LASTEXITCODE -or '1416549572' -notin @($ids)) { throw 'Manifest signature verification failed' }

    $data = Get-Content -Raw -LiteralPath $manifest | ConvertFrom-Json
    if ($data.schema_version -ne 1 -or $data.channel -cne 'preview' -or $data.version -cne $version) { throw 'Manifest differs from the requested release' }
    $assets = @($data.assets | Where-Object { $_.kind -ceq 'binary-bundle' -and $_.target -ceq $target })
    if ($assets.Count -ne 1 -or $assets[0].name -cne $name) { throw 'Expected one matching platform archive' }
    $archive = Get-PreviewFile $name
    if ((Get-Item -LiteralPath $archive).Length -ne $assets[0].size -or (Get-FileHash -LiteralPath $archive).Hash -ne $assets[0].sha256) { throw 'Platform archive differs from signed manifest' }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    $candidate = Join-Path $stage $binary
    try {
        $entries = @($zip.Entries | Where-Object { $_.FullName -ceq $binary })
        if ($entries.Count -ne 1) { throw 'Expected one executable in archive' }
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entries[0], $candidate)
    } finally { $zip.Dispose() }

    foreach ($path in $ownership,$destination) {
        $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint))) { throw "Expected an ordinary file at $path" }
    }
    if ([IO.File]::Exists($ownership) -and (Get-FileHash -LiteralPath $ownership).Hash -ne (Get-FileHash -LiteralPath $candidate).Hash) {
        throw 'Existing preview differs; use the documented upgrade procedure'
    }
    if ([IO.File]::Exists($destination)) {
        if (![IO.File]::Exists($ownership) -or (Get-FileId $destination) -ne (Get-FileId $ownership)) { throw 'Existing executable has different ownership' }
        if ($Uninstall) { [IO.File]::Delete($destination); [IO.File]::Delete($ownership) }
    } elseif ($Uninstall) {
        if ([IO.File]::Exists($ownership)) { [IO.File]::Delete($ownership) }
    } else {
        [void][IO.Directory]::CreateDirectory($BinDir)
        if (![IO.File]::Exists($ownership)) {
            $staged = Join-Path $BinDir ([guid]::NewGuid().ToString())
            try {
                [IO.File]::Copy($candidate, $staged)
                [IO.File]::Move($staged, $ownership)
            } finally { [IO.File]::Delete($staged) }
        }
        [void](New-Item -ItemType HardLink -Path $destination -Target $ownership)
        Write-Output "Installed $destination"
    }
} finally { Remove-Item -LiteralPath $stage -Force -Recurse }
