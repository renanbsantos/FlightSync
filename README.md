# FlightSync

> **Inspired by [FPV Sync](https://github.com/platy4/fpv-sync) by [platy4](https://github.com/platy4)**
>
> Thank you, platy4, for showing how a whole session of FPV footage can be matched and synchronized automatically. If you edit in Premiere Pro, check out [the original FPV Sync panel](https://github.com/platy4/fpv-sync#readme).

FlightSync is an independent project for DaVinci Resolve and is not affiliated with platy4.

FlightSync matches FPV flights across a batch of action camera recordings and goggle DVR or stickcam footage. It creates editable DaVinci Resolve timelines for the full session and each matched flight. Processing stays on your computer. FlightSync saves editable FCPXML files and a short report without copying or modifying the original recordings.

## Getting started on Windows

Choose **English** or **Português (Brasil)** in the top-right corner. FlightSync uses your system language on first launch and remembers your selection. Switching languages keeps your selected files, camera, layout and aspect ratio.

1. Download [FlightSync.exe for Windows x64](https://github.com/renanbsantos/FlightSync/releases/download/v0.3.1-beta/FlightSync.exe) from the [v0.3.1 Beta release](https://github.com/renanbsantos/FlightSync/releases/tag/v0.3.1-beta). [Verify the download](#verify-a-download) and run the executable. No Python installation is required. To run from source, follow the [development instructions](#development).
2. Select the drone’s action camera footage and the second camera’s recordings. Choose individual files (**Videos**) or one folder (**Folder**) per camera. FlightSync skips subfolders.
3. Choose **DVR** to match footage by visual similarity or **Stickcam** to match by shared audio. Select a layout, aspect ratio and output folder, then click **Create projects**.
4. In DaVinci Resolve, choose **File → Import → Timeline**. Select the session FCPXML or a single flight’s FCPXML. Keep media import and sizing information enabled. If prompted, select the resolution that matches your chosen format.

To skip step 4, [launch FlightSync from inside Resolve](#use-from-davinci-resolve) instead.

## Use from DaVinci Resolve

The FlightSync script for Resolve opens the FlightSync window from Resolve's menu and imports the timelines automatically when the analysis finishes. It works in the free version and in DaVinci Resolve Studio. It requires FlightSync v0.3.1 Beta or later.

### Install once

1. Copy `FlightSync.exe` to `%LOCALAPPDATA%\Programs\FlightSync\`. FlightSync also finds the executable in your **Downloads** or **Desktop** folder.
2. Download [FlightSync.lua](https://github.com/renanbsantos/FlightSync/releases/download/v0.3.1-beta/FlightSync.lua) from the same release and copy it to `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Utility\`.
3. Restart DaVinci Resolve.

In PowerShell, from the folder that contains both downloaded files:

```powershell
$app = "$env:LOCALAPPDATA\Programs\FlightSync"
$scripts = "$env:APPDATA\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Utility"
New-Item -ItemType Directory -Force $app, $scripts | Out-Null
Copy-Item .\FlightSync.exe $app
Copy-Item .\FlightSync.lua $scripts
```

### Run

1. Open a project in Resolve. An empty project works best.
2. Choose **Workspace → Scripts → Utility → FlightSync**. The FlightSync window opens.
3. Select the footage, layout, aspect ratio and output folder, then click **Create projects**.
4. The window closes when the analysis finishes. Resolve imports the session timeline and one timeline per flight into a new Media Pool bin and opens the **Edit** page.

If the open project is empty, FlightSync uses it and sets its resolution and 60 fps frame rate. If the project already contains timelines, FlightSync creates a new project named `FlightSync <output folder> <date>`, so your existing edits are never changed. Resolve may stop responding while the FlightSync window is open and continues when the window closes. Close the window without creating projects to cancel.

The free version of Resolve does not allow scripts to open their own panels, so the options stay in the FlightSync window. To run from a source checkout, set the `FLIGHTSYNC_ENGINE` user environment variable to the full command and restart Resolve, for example `"C:\FlightSync\.venv\Scripts\pythonw.exe" -X utf8 "C:\FlightSync\app.py"`. If nothing happens, open **Workspace → Console** to see the script messages.

## Layouts

| Layout | Portuguese label | Result |
| --- | --- | --- |
| Picture-in-picture (default) | PiP | The action camera fills the frame with a centered crop. The second camera appears in the lower-right corner. |
| Stacked | Empilhado | Action camera on top, DVR or stickcam below. |
| Side by side | Lado a lado | Action camera on the left, second camera on the right. |
| Sync only | Só sincronizar | Two aligned tracks with no position or scale adjustments. Hide the upper track to see the lower one. |
| All layouts | Todos | One analysis generates all four layouts for the session and each flight in the selected aspect ratio. |

All timelines use 60 fps. The default is **1:1** (1080 × 1080). Other options include **9:16** (1080 × 1920), **4:5** (1080 × 1350), **16:9** (1920 × 1080) and **4:3** (1440 × 1080).

Stacked and side-by-side layouts preserve the original framing, so black bars may appear. FlightSync lowers the second camera’s audio level.

## Faster analysis

FlightSync analyzes the two cameras in parallel. It tries CUDA and Direct3D 11 hardware decoding for DVR footage, then falls back to software decoding if unavailable. Keep DJI LRF files next to the originals for faster analysis.

Changing layouts or aspect ratios reuses numeric video and audio signatures in `%LOCALAPPDATA%\FlightSync\Cache` (up to 128 MiB). The cache contains no playable media. Moving a file or changing its size or timestamps triggers a fresh analysis. To force a full rescan, close FlightSync and remove this cache folder.

## Experimental features and limitations

- Select one secondary camera per run. DVR matching requires at least 45 seconds of similar footage. Stickcam matching requires at least 10 seconds of shared audio. Noise and clock drift can reduce accuracy.
- Starting with v0.3.1, FlightSync checks each DVR match against the full-resolution originals. It compensates for the frame rate difference between 59.94 fps action cameras and 60 fps DVRs by repeating or skipping single DVR frames, about once every 17 seconds. Earlier versions used FCPXML speed changes. Resolve does not import those reliably, so timelines from v0.3.0 and earlier can drift or start at the wrong point. Create new timelines instead of reusing them.
- Keep DJI LRF files next to their MP4 originals to speed up visual matching. FlightSync joins sequentially numbered DJI chapters when their recording times are contiguous.
- Check sync at the beginning and end of each flight. Position, scale and playback speed still need verification in Resolve. See `Summary.txt` (or `Resumo.txt` in Portuguese) for unmatched files.
- Keep source recordings in place. Generated timelines contain local file paths, so exclude them from public repositories.

## Verify a download

The [Windows workflow](.github/workflows/windows.yml) runs tests, builds the executable on a GitHub-hosted runner and checks that the app starts. A separate job generates a signed build provenance attestation. To check the executable with the GitHub CLI, run the following commands from the download folder.

```powershell
gh attestation verify .\FlightSync.exe --repo renanbsantos/FlightSync --signer-workflow renanbsantos/FlightSync/.github/workflows/windows.yml
Get-FileHash .\FlightSync.exe -Algorithm SHA256
```

Repeat both commands for `FlightSync.lua` if you use the Resolve script. Compare the hashes with `SHA256SUMS.txt`. The attestation identifies the build workflow and source commit. The executable does not have a Windows Authenticode signature, so SmartScreen may still show a warning.

## Development

Use 64-bit Python 3.14 with Tk on Windows. From the repository root, run these commands in a virtual environment to install dependencies, run tests and launch the app.

```powershell
python -m pip install -r requirements.txt
python -m unittest -b
python app.py
```

The Resolve script starts the app with `--resolve <result file>`. For automation, `app.py --run --hd <folder> --dvr <folder> --out <folder> --status <file>` runs the analysis without a window and writes progress and the generated timelines to the status file. Run `python app.py --run --help` for every option.

To build the Windows application, run the following command.

```powershell
python -m PyInstaller --windowed --onefile --collect-all av --name FlightSync app.py
```

The build outputs the application to `dist/FlightSync.exe`. FlightSync uses NumPy and PyAV. PyAV includes FFmpeg shared libraries. Review the dependency licenses before redistributing binaries.
