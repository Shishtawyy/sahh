<#
.SYNOPSIS
Smoke test of the per-user installer: a silent install, then a silent uninstall.

.DESCRIPTION
Run with -Action Install, then run the frozen-build tests against the installed folder, then run
with -Action Uninstall (docs/adr/0023). Any failed check throws, which fails the workflow step.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Install', 'Uninstall')][string]$Action,
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Version
)

$ErrorActionPreference = 'Stop'

# The identifier of sahh.iss; a test keeps the two equal.
$AppId = '8F838313-48B0-409B-ADA6-CB893F0A2B06'
$InstallDirectory = Join-Path $env:LOCALAPPDATA 'Programs\Sahh'
$ShortcutPath = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Sahh.lnk'
$UninstallKeyName = "Software\Microsoft\Windows\CurrentVersion\Uninstall\{$AppId}_is1"
$RunKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$StartupValueName = 'Sahh'
$UnrelatedValueName = 'SahhSmokeTestUnrelated'
$WaitSeconds = 60
$TrayStartSeconds = 3
$SilentArguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')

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

function Get-RunValue {
    param([string]$Name)
    (Get-ItemProperty -Path $RunKey -Name $Name -ErrorAction SilentlyContinue).$Name
}

function Invoke-Silently {
    param([string]$FilePath, [string[]]$Arguments, [string]$Log)
    $process = Start-Process -FilePath $FilePath -ArgumentList ($Arguments + "/LOG=$Log") -Wait -PassThru
    if ($process.ExitCode -ne 0) {
        if (Test-Path $Log) { Get-Content $Log -Tail 40 }
        throw "Smoke test failed: $FilePath exited with $($process.ExitCode)"
    }
}

function Test-Install {
    Assert-That (-not (Test-Path $InstallDirectory)) "$InstallDirectory exists before the installation"
    $log = Join-Path ([System.IO.Path]::GetTempPath()) 'sahh-install.log'
    Invoke-Silently -FilePath $Installer -Arguments ($SilentArguments + '/SP-') -Log $log

    foreach ($name in 'sahh-tray.exe', 'sahh.exe') {
        Assert-That (Test-Path (Join-Path $InstallDirectory $name)) "$name is not installed"
    }
    $reported = (& (Join-Path $InstallDirectory 'sahh.exe') --version | Out-String).Trim()
    Assert-That ($reported -eq "sahh $Version") "sahh --version printed '$reported'"

    Assert-That (Test-Path $ShortcutPath) "the Start menu shortcut is missing at $ShortcutPath"
    $target = (New-Object -ComObject WScript.Shell).CreateShortcut($ShortcutPath).TargetPath
    Assert-That ($target -eq (Join-Path $InstallDirectory 'sahh-tray.exe')) "the shortcut targets '$target'"

    # A per-user installation registers under HKCU, which is what Settings, Apps lists.
    $entry = Get-ItemProperty -Path "HKCU:\$UninstallKeyName"
    Assert-That ($entry.DisplayName -eq 'Sahh') "DisplayName is '$($entry.DisplayName)'"
    Assert-That ($entry.DisplayVersion -eq $Version) "DisplayVersion is '$($entry.DisplayVersion)'"
    Assert-That ($entry.Publisher -eq 'Shishtawyy') "Publisher is '$($entry.Publisher)'"
    Assert-That ($entry.DisplayIcon -like '*sahh-tray.exe*') "DisplayIcon is '$($entry.DisplayIcon)'"
    Assert-That (-not (Test-Path "HKLM:\$UninstallKeyName")) 'the installation registered machine-wide'
    Assert-That (-not (Test-Path "HKLM:\SOFTWARE\WOW6432Node\$UninstallKeyName")) 'the installation registered machine-wide'
    Write-Host "Installed Sahh $Version to $InstallDirectory"
}

function Test-Uninstall {
    $tray = Join-Path $InstallDirectory 'sahh-tray.exe'
    Start-Process -FilePath $tray
    Start-Sleep -Seconds $TrayStartSeconds
    if (-not (Get-Process -Name 'sahh-tray' -ErrorAction SilentlyContinue)) {
        # A runner without a notification area ends the tray at once; the stop is then untested.
        Write-Warning 'sahh-tray is not running, so stopping a running copy is not exercised'
    }

    New-ItemProperty -Path $RunKey -Name $StartupValueName -Value "`"$tray`"" -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RunKey -Name $UnrelatedValueName -Value 'unrelated.exe' -PropertyType String -Force | Out-Null

    $log = Join-Path ([System.IO.Path]::GetTempPath()) 'sahh-uninstall.log'
    Invoke-Silently -FilePath (Join-Path $InstallDirectory 'unins000.exe') -Arguments $SilentArguments -Log $log
    # The uninstaller copies itself to a temporary folder and returns before it is done.
    Wait-Until { -not (Test-Path $InstallDirectory) } "$InstallDirectory was not removed"

    Assert-That (-not (Get-Process -Name 'sahh-tray' -ErrorAction SilentlyContinue)) 'sahh-tray is still running'
    Assert-That (-not (Test-Path $ShortcutPath)) 'the Start menu shortcut is still there'
    Assert-That (-not (Test-Path "HKCU:\$UninstallKeyName")) 'the Apps entry is still there'
    Assert-That ($null -eq (Get-RunValue $StartupValueName)) 'the Start with Windows entry is still there'
    Assert-That ((Get-RunValue $UnrelatedValueName) -eq 'unrelated.exe') 'an unrelated startup entry was removed'
    Remove-ItemProperty -Path $RunKey -Name $UnrelatedValueName
    Write-Host 'Uninstalled Sahh'
}

if ($Action -eq 'Install') { Test-Install } else { Test-Uninstall }
