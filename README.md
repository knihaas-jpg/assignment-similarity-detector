# Assignment Similarity Detector

A local tool for helping teachers review large sets of assignment submissions. It compares text files in a folder, ranks eligible pairs by similarity, and creates an HTML report with shared passages highlighted.

**This tool helps a human review work. A similarity score is not proof of copying or misconduct.**

## Requirements

- Python 3.9 or newer
- No third-party packages

## Quick start

### Mentor demo

Start the local web interface:

```powershell
python web_app.py
```

It opens the ASD overview page in your browser. From there, choose **Open the scanner** to scan a folder or **Run sample demo** to see fictional submissions, a ranked match, and how short and empty files are handled. You can return to the overview with its navigation link. Press `Ctrl+C` in PowerShell to stop the app. The web interface uses only Python's built-in libraries and listens on your computer only.

The overview explains the scan workflow and what the results include. Ranked pairs can be downloaded as CSV after a scan.

## Hosted mentor demo

The `render.yaml` file defines a public Render demo. The hosted server scans only the fictional files bundled in `sample_submissions/` and does not accept uploaded files or scan arbitrary server folders. Its scanner offers a browser-side folder picker (or a multiple-file picker in browsers without folder-picker support). Selected text files are read and compared in browser memory; their contents are not placed in a request or sent to the website. Keep the hosted page open while reviewing those results. For path-based scans, use the local version.

The free Render service can sleep after 15 minutes without visits. Its first visit after sleeping may take about a minute to load.

### Command line

```powershell
python similarity_detector.py "C:\path\to\submissions"
```

The report is saved as `similarity_report.html` in the current folder. To choose a different report path or minimum length:

```powershell
python similarity_detector.py "C:\path\to\submissions" --output "C:\path\to\report.html" --min-words 30
```

## Supported files

`.txt`, `.md`, `.py`, `.js`, `.ts`, `.java`, `.c`, `.cpp`, `.html`, and `.css` files. The tool scans only the selected folder, not its subfolders.

## How it works

- Normalizes case and whitespace for comparison while showing original text in the report.
- Compares each eligible pair and ranks results by a sequence-based similarity score.
- Highlights matching passages in the report.
- Excludes empty submissions and files shorter than the configured word minimum from pair rankings; it lists them in the report instead.
- Reports unreadable files as skipped.

The score is a rough signal. Shared assignment templates, common phrases, quotations, and short files can affect it. Review the passages and context yourself before drawing conclusions. The tool does not determine who copied from whom or whether misconduct occurred.

## Privacy

The local version reads the selected folder on your computer and does not upload submission content. In hosted mode, the browser picker reads selected text files into browser memory and performs the comparisons there; file contents are not included in any request. The hosted server itself scans only bundled fictional samples and rejects requests for arbitrary server paths. Do not add real student work to the public repository or publish generated reports.

## Project files

- `similarity_detector.py` — command-line tool
- `web_app.py` — local folder scanner, hosted browser-side scanner, and sample demo
- `sample_submissions/` — fictional files used by the one-click demo
- `PRD.md` — product requirements and scope
- `CODE_GUIDE.md` — beginner-friendly explanation of how the project works
- `render.yaml` — free Render web service configuration for the hosted sample demo
