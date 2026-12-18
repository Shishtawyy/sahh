<#
.SYNOPSIS
Smoke test of the Store package: register its unpacked layout, start it with package identity,
then remove it.

.DESCRIPTION
Run with -Action Register, then run the frozen-build tests against the layout, then run with
-Action Remove (docs/adr/0025). The package is unsigned, so Windows registers it only from a
layout folder in developer mode, which this script turns on. Runs under Windows PowerShell 5.1,
where the Appx cmdlets are native.

A runner that cannot register packages at all (no Appx cmdlets, or developer mode refused) gets
a warning and MSIX_REGISTERED=false in GITHUB_ENV; any other failure throws and fails the step.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Register', 'Remove')][string]$Action,
    [Parameter(Mandatory)][string]$Layout,
    [Parameter(Mandatory)][string]$FamilyName,
    [Parameter(Mandatory)][string]$Version,
    # Moves an existing unpackaged data folder aside, so that the files the packaged copy creates
    # land in the package's own folder, as they do on a machine that never ran the installer.
    [switch]$SetAsideUnpackagedData
)

$ErrorActionPreference = 'Stop'

$PackageName = 'Shishtawy.Sahh'
$ApplicationId = 'Sahh'
$DeveloperModeKey = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock'
$UnpackagedData = Join-Path $env:LOCALAPPDATA 'Sahh'
$SetAsideData = Join-Path $env:LOCALAPPDATA 'Sahh.smoke-test-set-aside'
# Files a packaged app creates under AppData are kept in the package's LocalCache and merged into
# the AppData view of the app (Windows 10 1903 and later).
$PackagedLog = Join-Path $env:LOCALAPPDATA "Packages\$FamilyName\LocalCache\Local\Sahh\sahh-tray.log"
$WaitSeconds = 60
# 0x80073CFF: the package needs developer mode or a trusted signature.
$DeveloperModeRequired = -2147009281

function Assert-That {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) {
        throw "Smoke test failed: $Message"
    }
}

function Wait-Until {
    param([scriptblock]$Condition, [string]$Message)
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    while (-not (& $Condition)) {
        Assert-That ((Get-Date) -lt $deadline) "$Message within $WaitSeconds seconds"
        Start-Sleep -Milliseconds 500
    }
}

function Skip-Registration {
    param([string]$Reason)
    Write-Warning "The package was not registered: $Reason"
    Write-Host "::warning::MSIX smoke test skipped: $Reason"
    if ($env:GITHUB_ENV) { 'MSIX_REGISTERED=false' | Out-File -FilePath $env:GITHUB_ENV -Append -Encoding utf8 }
}

function Get-SahhPackage {
    Get-AppxPackage -Name $PackageName -ErrorAction SilentlyContinue
}

function Test-Register {
    if (-not (Get-Command Add-AppxPackage -ErrorAction SilentlyContinue)) {
        Skip-Registration 'the Appx cmdlets are not available on this runner'
        return
    }
    try {
        New-Item -Path $DeveloperModeKey -Force | Out-Null
        New-ItemProperty -Path $DeveloperModeKey -Name AllowDevelopmentWithoutDevLicense -Value 1 -PropertyType DWord -Force | Out-Null
    }
    catch {
        Skip-Registration "developer mode could not be turned on: $($_.Exception.Message)"
        return
    }
    if (Test-Path $UnpackagedData) {
        Assert-That $SetAsideUnpackagedData.IsPresent "$UnpackagedData exists; pass -SetAsideUnpackagedData to move it aside"
        Move-Item -Path $UnpackagedData -Destination $SetAsideData -Force
    }

    $manifest = Join-Path (Resolve-Path $Layout).Path 'AppxManifest.xml'
    try {
        Add-AppxPackage -Register $manifest
    }
    catch {
        if ($_.Exception.HResult -eq $DeveloperModeRequired) {
            Skip-Registration 'this runner refuses unsigned packages even in developer mode'
            return
        }
        throw
    }

    $package = Get-SahhPackage
    Assert-That ($null -ne $package) 'the package is not registered'
    Assert-That ($package.Version -eq $Version) "the registered version is '$($package.Version)'"
    Assert-That ($package.PackageFamilyName -eq $FamilyName) "the family name is '$($package.PackageFamilyName)'"
    Assert-That ($package.SignatureKind -eq 'None') "the package is signed ($($package.SignatureKind))"

    # Started through its application id, Sahh runs with package identity, as the Store starts it.
    Start-Process -FilePath "shell:AppsFolder\$FamilyName!$ApplicationId"
    Wait-Until { Test-Path $PackagedLog } "the packaged copy did not write $PackagedLog"
    Assert-That (-not (Test-Path (Join-Path $UnpackagedData 'sahh-tray.log'))) 'the packaged copy wrote its log outside the package'

    Start-Sleep -Seconds 5
    $log = Get-Content -Raw $PackagedLog
    if ($log -match 'sahh-tray started') {
        # Start with Windows is on by default, so the first start enables the StartupTask.
        Assert-That ($log -match 'wrote the sign-in entry') 'the packaged copy did not enable its startup task'
        Assert-That ($log -notmatch 'cannot update the sign-in entry') 'the startup task refused the packaged copy'
    }
    else {
        # A runner without a notification area ends the tray before the startup setting applies.
        Write-Warning 'sahh-tray did not stay up, so the startup task was not exercised'
    }
    Get-Process -Name 'sahh-tray' -ErrorAction SilentlyContinue | Stop-Process -Force
    if ($env:GITHUB_ENV) { 'MSIX_REGISTERED=true' | Out-File -FilePath $env:GITHUB_ENV -Append -Encoding utf8 }
    Write-Host "Registered $($package.PackageFullName)"
}

function Test-Remove {
    Get-Process -Name 'sahh-tray' -ErrorAction SilentlyContinue | Stop-Process -Force
    $package = Get-SahhPackage
    Assert-That ($null -ne $package) 'the package is not registered'
    Remove-AppxPackage -Package $package.PackageFullName
    Assert-That ($null -eq (Get-SahhPackage)) 'the package is still registered'
    Wait-Until { -not (Test-Path (Join-Path $env:LOCALAPPDATA "Packages\$FamilyName")) } 'the package data was not removed'
    if (Test-Path $SetAsideData) {
        # The frozen-build tests ran the layout without identity and wrote a folder of their own.
        if (Test-Path $UnpackagedData) { Remove-Item -Recurse -Force $UnpackagedData }
        Move-Item -Path $SetAsideData -Destination $UnpackagedData -Force
    }
    Write-Host 'Removed the package'
}

if ($Action -eq 'Register') { Test-Register } else { Test-Remove }
