Windows x64 build of the Sahh tray application and the `sahh` command-line tool.

**Install:** unzip `Sahh-<version>-windows-x64.zip` and run `sahh-tray.exe` from the `Sahh`
folder. Nothing is installed, and nothing leaves the machine.

**Not code-signed yet.** Windows SmartScreen shows "Windows protected your PC" on the first
start. Choose **More info**, then **Run anyway**.

**Verify the download.** `SHA256SUMS.txt` lists the SHA-256 checksum of the zip. Compare it with
the output of:

```powershell
Get-FileHash .\Sahh-<version>-windows-x64.zip -Algorithm SHA256
```
