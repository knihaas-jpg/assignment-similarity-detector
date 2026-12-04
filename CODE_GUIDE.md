# Beginner Code Guide

This guide explains how the Assignment Similarity Detector is organized and where to look when you want to change it.

## Run the project

Open PowerShell in the project folder and run:

```powershell
python web_app.py
```

The app opens the ASD overview page in your browser. The right side explains the scan steps and what results include. Use **Open the scanner** to enter a folder, or choose **Run sample demo** to compare the fictional example files. From the scanner, use **Overview** to return to the landing page. Stop the app by pressing `Ctrl+C` in PowerShell.

The hosted mentor preview is different: it only runs the included fictional sample. It cannot read a folder on your computer and does not accept real submissions.

You can also run the original command-line version:

```powershell
python similarity_detector.py "C:\path\to\submissions"
```

## What happens during a scan

1. The overview page at `/` offers navigation to the scanner at `/scan` or starts the sample demo.
2. The scanner receives the folder location and checks that it exists.
3. It calls `read_submissions` in `similarity_detector.py` to read supported files.
4. Empty and unreadable files are listed separately. Files below the minimum word count are shown as too short and are not compared.
5. `compare` checks each eligible pair of word sequences and returns a score plus the matching text ranges.
6. The browser page sorts the pairs from highest score to lowest and highlights shared passages. Each scan gets its own ID so its CSV button downloads the matching results.

The score is a rough comparison signal. It is not proof of copying, and a person should always review the passages in context.

## Files in this project

- `web_app.py` — local website, sample-only hosted mode, results page, and CSV download.
- `similarity_detector.py` — reads files, compares pairs, highlights text, and creates the command-line HTML report.
- `sample_submissions/` — fictional text files used by the sample demo. There are two similar files, one short file, and one empty file.
- `README.md` — quick setup and usage instructions.
- `PRD.md` — product goals, requirements, and scope.
- `render.yaml` — instructions for Render to start the public sample-only preview.

## Useful places to make changes

- To change the website colors or spacing, look for the CSS inside `render_page` in `web_app.py`. The colors are near the start of the `<style>` section in the `:root` variables.
- To change the default minimum words, edit `MIN_WORDS_DEFAULT` near the top of `web_app.py` and the default value in `similarity_detector.py`.
- To change which file types are scanned, edit `SUPPORTED_EXTENSIONS` near the top of `similarity_detector.py`.
- To change what the CSV contains, edit `ranked_pairs_csv` in `web_app.py`.
- To change how many recent scans can still be downloaded, edit `MAX_SAVED_SCANS` near the top of `web_app.py`.
- To replace the fictional example, edit the files in `sample_submissions/`.

## Python terms in plain language

- A **function** is a named set of steps, such as `run_scan`.
- A **list** holds several items, such as the files or ranked pairs.
- A **dictionary** keeps related values together, such as a file name and its text.
- A **route** is a website address handled by the app. `/scan` starts a scan; `/download.csv` sends the ranked-pairs file to your browser.
- A **module** is a Python file. `web_app.py` reuses functions from `similarity_detector.py` by importing them.

## Privacy note

The local website binds to your own computer (`127.0.0.1`) and does not upload submissions. The hosted preview binds to the web host so mentors can open it, but it only scans the fictional sample files included in the project. Keep any downloaded CSV or report private because it may contain student work or file names.
