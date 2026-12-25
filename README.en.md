# ResurgeBoot

**[Versión en español](README.md)**

ResurgeBoot creates, **from Windows**, a USB drive to install macOS versions that Apple no longer allows on old Macs (Big Sur to Tahoe). It uses Dortania's [OpenCore Legacy Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher) (OCLP). It works like Rufus: no account, no installation, no setup.

> **ResurgeBoot is not an official project and is not affiliated with, endorsed by or supported by Dortania or Acidanthera.**
> If you have problems with ResurgeBoot, do not report them to Dortania: report them to this project.
>
> This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.

> ⚠️ **Status: testing.** It has not been tried on a real Mac yet (see [What is verified and what is not](#what-is-verified-and-what-is-not)). That is why **simulation mode** is on by default.

## What it does

1. Downloads the **macOS recovery** from Apple's servers (with `macrecovery`, from OpenCorePkg) and verifies it with Apple's signature.
2. Builds OCLP's **OpenCore EFI** for the Mac model you choose and validates it with `ocvalidate` (OpenCore's official tool).
3. Downloads the **OCLP installer** (`OpenCore-Patcher.pkg`) from GitHub and checks its SHA-256.
4. Erases the USB drive and prepares two FAT32 partitions (GPT table):
   - **OPENCORE** (2.5 GB, EFI type): OpenCore and the recovery. The Mac shows it as "EFI Boot"; macOS hides it.
   - **RESURGE** (the rest): `OpenCore-Patcher.pkg` and `LEEME-ResurgeBoot.txt` with the steps to follow on the Mac. macOS shows it in the Finder.

The EFI and the `.pkg` always come from **the same OCLP version**.

## Requirements

- Windows 10 or 11 (64-bit). Nothing else needs to be installed.
- A **removable USB drive** of about 4 GB or more. **It will be completely erased.**
- An internet connection on the PC (about 1.5–2 GB are downloaded).
- To install on the Mac: often, **wired internet (Ethernet)**. See below.

## How to use it

1. Download `ResurgeBoot-x.y.z.zip` and **extract all of it**. Do not run anything from inside the ZIP.
2. Open `ResurgeBoot.exe`. It asks for administrator rights, which are needed to erase and format the USB drive.
   - The program is not digitally signed. If Windows shows "Windows protected your PC", click **More info → Run anyway**.
3. Click **Choose device** and search for your Mac by identifier (`iMac14,4`), name, year or size.
   - On the Mac, the identifier is in: Apple menu → About This Mac → More Info → System Report → "Model Identifier".
4. Choose the **macOS version**. The one marked *recommended* is the newest one with a stable OCLP release.
5. Choose the **USB drive**. Only removable USB drives are listed: the system disk and fixed disks are never shown.
6. Untick **Simulation mode** only when you want to write for real.
7. Click **START**. ResurgeBoot shows the drive's name and size and asks for confirmation before erasing it.
8. You can click **RUN IN BACKGROUND**. Progress shows on the taskbar button, and a notification appears when it finishes.

### Simulation mode

With simulation mode on, ResurgeBoot does everything that does not touch the USB drive: it contacts Apple and GitHub, and builds and validates the EFI in a temporary folder. For the rest, it only shows what it would do (the exact PowerShell and `diskpart` commands and the files it would copy). **Nothing is written to any disk.**

## On the Mac

These steps are also in `LEEME-ResurgeBoot.txt`, on the USB drive.

1. If possible, connect the Mac to the internet **with a cable**.
2. Power on holding the **Option (Alt)** key and choose **EFI Boot**.
3. In the OpenCore menu, choose the macOS recovery.
4. For a clean install, erase the internal disk with Disk Utility (APFS / GUID). **This erases everything on the Mac.**
5. Choose **Reinstall macOS**. Each time the Mac restarts, hold Option again and choose **EFI Boot**.
6. Once in macOS, install `OpenCore-Patcher.pkg` from the USB drive and open the **OpenCore-Patcher** app:
   - **Build and Install OpenCore** → to the internal disk, so you no longer need the USB drive.
   - **Post-Install Root Patch** → **Start Root Patching**, then restart.

### Root patches must be applied by hand the first time

We checked this by reading the code of OCLP 2.5.1 and 3.0.0-rc.5; it has not been tested on a Mac:

- `OpenCore-Patcher.pkg` installs only the app and its helper tool (`ci_tooling/build_modules/package.py`). **It does not install the automatic prompt.**
- The service that prompts when root patches are missing (`com.dortania.opencore-legacy-patcher.auto-patch`) is installed **after the first manual root patch** (`sys_patch/sys_patch.py`, `InstallAutomaticPatchingServices`).
- OCLP also has `AutoPkg-Assets.pkg`, but that package patches and **restarts the Mac right after it is installed**, because it is meant to go inside the macOS installer. ResurgeBoot does not use it.

**So: the first time, you must open OpenCore-Patcher and click "Post-Install Root Patch".** After that, OCLP prompts by itself when a macOS update removes the patches.

### Wired internet (Ethernet)

The recovery downloads macOS from Apple, so it needs internet. On many old Macs, Wi-Fi **does not work until root patches are applied**. ResurgeBoot warns you when you choose the model and again before starting. The rule comes from OCLP's code (`sys_patch/patchsets/hardware/networking/`):

- Legacy Wi-Fi (Broadcom 4331/43224, Atheros): needs a root patch from **Monterey** on.
- Broadcom 4360/NIC Wi-Fi: needs a root patch from **Sonoma** on.
- Models without built-in Wi-Fi: always wired.
- Mac Pro (replaceable cards) and chips with no rule in OCLP: marked "verify".

If your Mac has no Ethernet port, you will need a USB or Thunderbolt to Ethernet adapter. That information (whether the model has a port) is inferred from Apple's specifications and should be reviewed. See [docs/BASE-DE-DATOS.md](docs/BASE-DE-DATOS.md) (in Spanish).

### macOS Tahoe (26)

Only OCLP **3.0.0-rc.5**, which is still a test release (*pre-release*), supports Tahoe. ResurgeBoot marks it as **beta** and warns before starting. All other versions use OCLP **2.5.1** (stable).

## Safety

- Only **removable drives** are listed (USB, SD or MMC with "Removable Media"). The system disk, the boot disk and any fixed disk are **always excluded**.
- Before erasing, ResurgeBoot shows the drive's **name and size** and asks for explicit confirmation. The default button is "No".
- Right before formatting, the engine **checks again** that the disk is still the same one (by its unique ID). If it changed, it stops.
- All downloads happen **before** the USB drive is touched. If something fails or you cancel during the downloads, the drive is not modified.
- If you cancel while the drive is being erased or written, ResurgeBoot warns you that it will be left incomplete. While it is writing, Windows also asks before shutting down.

## What is verified and what is not

ResurgeBoot offers every macOS version that OpenCore Legacy Patcher supports for each model, **without hiding any**. Next to each version, the app says how much has been checked on that model:

- **tested**: full install on a real Mac of that model, and normal use afterwards.
- **partly tested**: on a real Mac, the recovery boots and the installer finds macOS, but the install was not completed.
- **failed in tests**: tested on a real Mac and it did not work. The app warns before starting.
- **untested**: nobody has tested it on that model yet.
- **beta** (added to the above): that OpenCore Legacy Patcher version is still a pre-release.

### Tests on real Macs

This table comes from [engine/data/verificado.json](engine/data/verificado.json), the same file the app uses.

<!-- verificado:inicio -->
| Model | macOS | Method | Level | Result | Date |
|---|---|---|---|---|---|
| iMac14,4 | Ventura | Online recovery | ✅ tested | Full install from recovery, OpenCore on the internal disk and root patches (Intel Haswell). One week of stable use. | 2026-12-20 |
| iMac14,4 | Sequoia | Online recovery | 🟡 partly tested | Recovery boots and the installer finds macOS. The install was not completed. | 2026-12 |

Any model and version combination not in this table is **untested**.
<!-- verificado:fin -->

If you try ResurgeBoot on your Mac, tell us the model, the macOS version and what happened (even if it failed).

### Verified on Windows

- Windows 11 and **Windows Sandbox** (a clean Windows): the app opens and works.
- Real USB drive (PHILIPS, 32 GB): it is erased and prepared with both partitions; the Mac boots it as "EFI Boot".
- macrecovery gets the recovery images from Apple and they are verified with Apple's signature.
- The EFI builds and passes `ocvalidate` for **all** models: 83 with OCLP 2.5.1 and 86 with 3.0.0-rc.5. Also with the packaged engine, without Python installed.
- Automated engine tests: disk rules (removable only), partitions, volume wait, texts in both languages and the database.

### Not verified

- Every model except the iMac14,4, and Big Sur, Monterey, Sonoma and Tahoe on any Mac.
- Macs that need a network cable for the recovery.
- Cancelling halfway through erasing or copying a real USB drive (only tested in simulation).
- Other disks connected at the same time (external USB disk, card reader): only with simulated automated tests.

Technical details in [docs/VERIFICACION-PASO1.md](docs/VERIFICACION-PASO1.md) (Spanish).

## Antivirus, SmartScreen and checksums

ResurgeBoot **is not digitally signed yet**. Because of that:

- **Windows SmartScreen** may show "Windows protected your PC". If you downloaded ResurgeBoot from the official releases page and the checksum matches (see below), click "More info" → "Run anyway".
- **Some antivirus programs may flag it as suspicious** even though it is not (a *false positive*). This usually happens because:
  - the engine is packaged with PyInstaller, a method some malware also uses;
  - it asks for administrator rights;
  - it uses PowerShell and diskpart to erase the USB drive.

  During development, Avast blocked copying the engine.

**How to check that your copy is genuine:**

1. Each release comes with `ResurgeBoot-x.y.z.zip.sha256`. In PowerShell, compute your ZIP's checksum and compare:
   ```powershell
   Get-FileHash .\ResurgeBoot-0.1.0.zip -Algorithm SHA256
   ```
2. Inside the folder, `SHA256SUMS.txt` has the checksums of `ResurgeBoot.exe` and the engine. You can look them up on [VirusTotal](https://www.virustotal.com/) without uploading the files.
3. If your antivirus blocks it, **do not turn it off completely**. Check the checksum and, if it matches, add an exception only for the ResurgeBoot folder. You can also report the false positive to your antivirus vendor.

The code is open source: you can also build it yourself (next section).

## Building from source

You need Windows 10/11 and [Python](https://www.python.org/) 3.12 or newer (tested with 3.14) on the PATH. From the project folder, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The script:

1. Creates an isolated environment in `build\venv` and installs PyInstaller (pinned versions in `engine\requirements-build.txt`).
2. Downloads Dortania's and Acidanthera's code from GitHub (`engine\tools\fetch_vendor.py`), at pinned versions.
3. Runs the engine tests, packages the engine with PyInstaller and checks the packaged engine.
4. Compiles the interface with the C# compiler that comes with Windows (no Visual Studio needed).
5. Puts the result in `dist\ResurgeBoot\` and `dist\ResurgeBoot-x.y.z.zip`, with their SHA-256 checksums (`SHA256SUMS.txt` inside the folder and `ResurgeBoot-x.y.z.zip.sha256` next to the ZIP).

The script does not touch any disk.

### Layout

| Folder | Contents |
|---|---|
| `ui\` | Interface (C# WinForms, .NET Framework 4.8). Texts in `ui\resources\Strings.es.resx` / `Strings.en.resx`. |
| `engine\resurgeboot\` | Engine (Python): downloads, EFI, USB drive, model database, texts. |
| `engine\resurgeboot_engine.py` | Engine command line. The interface talks to it with JSON Lines (see `engine\resurgeboot\protocol.py`). |
| `engine\data\models.json` | Model database, generated by `engine\tools\build_models_db.py` from OCLP's data. |
| `engine\vendor\` | Dortania's and Acidanthera's code (downloaded; not in the repository). |
| `docs\` | Sources and technical decisions (in Spanish). |

## Contributing

- Tried it on your Mac? Tell us the result, even if it failed: that helps the most. Use the "Result on a Mac" issue template.
- Before changing the code, read [CONTRIBUTING.md](CONTRIBUTING.md): ResurgeBoot erases disks and there are mandatory safety rules.
- Release steps: [docs/PUBLICAR.md](docs/PUBLICAR.md) (Spanish).

## Licenses and credits

- ResurgeBoot's own code is distributed under the **BSD 3-Clause** license ([LICENSE.txt](LICENSE.txt)).
- **OpenCore Legacy Patcher**, by Dortania and contributors: its code and *payloads* are used unmodified, under its own BSD-style license. *This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.*
- **macrecovery** and **ocvalidate**, from [OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) (Acidanthera): BSD 3-Clause license.
- **Python**, **packaging** and **PyInstaller** are included in the packaged engine.

The full text of every third-party license is in `THIRD-PARTY-NOTICES.txt`, inside the ZIP.

"Mac", "macOS" and "iMac" are trademarks of Apple Inc. ResurgeBoot is not related to Apple.
