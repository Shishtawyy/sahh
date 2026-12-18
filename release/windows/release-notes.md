Windows x64 installer for the Sahh tray application and the `sahh` command-line tool, for
Windows 10 and 11.

**Install:** run `Sahh-*-setup.exe`. It installs for the current user only, needs no administrator
rights, and puts Sahh in `%LOCALAPPDATA%\Programs\Sahh`, with a Start menu shortcut and an entry
in Settings, Apps. Sahh starts with Windows by default; turn that off in Settings, General.
Nothing is sent over the network.

**Not code-signed yet.** Windows SmartScreen shows "Windows protected your PC" when the installer
starts. Choose **More info**, then **Run anyway**.

**Verify the download.** `SHA256SUMS.txt` lists the SHA-256 checksum of the installer. Compare it
with the output of:

```powershell
Get-FileHash .\Sahh-*-setup.exe -Algorithm SHA256
```

**Uninstall:** Settings, Apps, Sahh. The uninstaller stops a running Sahh and removes the Start
with Windows entry. Settings and the log stay in your profile.
