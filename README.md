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

It opens the ASD overview page in your browser. From there, choose **Open the scanner** to enter a folder or **Run sample demo** to see fictional submissions, a ranked match, and how short and empty files are handled. You can return to the overview with its navigation link. Press `Ctrl+C` in PowerShell to stop the app. The web interface uses only Python's built-in libraries and listens on your computer only.

The overview explains the scan workflow and what the results include. Ranked pairs can be downloaded as CSV after a scan.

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

The tool processes files locally and does not upload submission content. Keep reports private because they may contain student work.

## Project files

- `similarity_detector.py` — command-line tool
- `web_app.py` — local browser interface for a live demo
- `sample_submissions/` — fictional files used by the one-click demo
- `PRD.md` — product requirements and scope
- `CODE_GUIDE.md` — beginner-friendly explanation of how the project works
