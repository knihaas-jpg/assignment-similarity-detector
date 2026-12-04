# Product Requirements Document: Assignment Similarity Detector

## 1. Product summary

The Assignment Similarity Detector is a local tool for teachers who need to review many student submissions. It reads files from a folder, compares submission pairs, ranks them by similarity, and produces a report that highlights shared passages. It helps a teacher decide what needs a closer look; a similarity score is not a finding of misconduct.

**Current project status:** The command-line tool and local browser interface are implemented. Hosted mode includes a browser-side local-file scan, plus a server-side fictional sample demo. Selected file contents are processed in browser memory and are not sent to the server. The interface also includes a two-column overview, local path scans, and ranked-pair CSV export. This PRD records the assignment brief shown in the supplied screenshot and expands it into product goals, scope, and acceptance criteria. The README is the run guide.

## 2. Problem

When a class has many submissions, manually comparing every pair takes too long. Teachers need a quick way to find unusually similar work and see the matching text in context. Empty and very short submissions can produce misleading comparisons, so the tool must handle them carefully.

## 3. Goals

- Scan a teacher-selected folder of submissions.
- Compare all eligible submission pairs and rank them from most to least similar.
- Show an understandable similarity score and the passages shared by each pair.
- Clearly identify files that could not be read, are empty, or are too short to score reliably.
- Keep the teacher in control of interpretation and follow-up.

## 4. Non-goals for the first version

- Decide whether a student cheated or make disciplinary recommendations.
- Search the internet or compare against external sources.
- Identify authorship, intent, or who copied from whom.
- Support every document format, handwriting, or image-based PDF.
- Upload submissions to a cloud service.

## 5. Users

**Primary user:** A teacher reviewing a folder of submissions for one assignment.

**User needs:** Choose a folder, run a comparison, find the strongest matches, inspect the evidence, and understand limitations without needing technical expertise.

## 6. Core workflow

1. The teacher places submissions in a folder.
2. The teacher starts the local browser interface or command-line tool. For a presentation, the teacher can use the included sample submissions.
3. The tool reads supported files and reports skipped or problematic files.
4. It compares every eligible pair and sorts the results by score.
5. The teacher reviews highlighted passages in the local browser results or opens the CLI-generated HTML report.
6. The teacher makes any judgment independently and can disregard weak or coincidental matches.

## 7. Functional requirements

### P0 — required for a useful first version

- Accept a folder path and scan supported plain-text files (`.txt`, `.md`, `.py`, `.js`, `.ts`, `.java`, `.c`, `.cpp`, `.html`, `.css`).
- Read files as UTF-8, with a clear warning for files that cannot be decoded or read.
- Ignore empty files for pair scoring and list them separately.
- Mark very short submissions as insufficient evidence; do not rank pairs containing them.
- Normalize case and whitespace for matching while preserving original text for display.
- Compare all eligible file pairs, assign a percentage score, and rank highest first.
- Produce an HTML report showing file names, scores, matching text, and file status.
- Let a teacher download the ranked pair summary as a CSV file.
- In hosted mode, allow a presenter to select a folder or multiple supported text files and compare them entirely in browser memory. Do not submit file content by form, request, or network call.
- Provide a split-screen overview with a softly blended ASD brand panel on the left and a How it works / What you'll see card on the right. Include clear actions to open the scanner and run the sample demo.
- Display each pair's score below its highlighted passages and support predictable, responsive page scrolling.
- Escape file content before inserting it into HTML.
- Explain in the report that similarity is a review aid, not proof of copying.

### P1 — useful improvements

- Allow the teacher to choose the output report location and minimum word count.
- Add command-line summary output and progress for large folders.
- Add configurable file extensions and ignored folders.
- Improve matching for reordered or edited passages and repeated common phrases.
- Add progress feedback for large scans.

### P2 — future possibilities

- Optional support for DOCX and selectable-text PDFs.

## 8. Similarity and short-file policy

The first version compares normalized word sequences using a transparent sequence-matching method. The score is a heuristic: it can be affected by templates, common prompts, quotations, and short work. Submissions below the minimum word count are listed as too short and excluded from ranking. Empty files are listed as empty and excluded. The threshold must be visible and configurable so teachers can understand the rule being applied.

## 9. Report requirements

- Show the scan folder, scan time, supported formats, and minimum word count.
- List the number of files read, skipped, empty, or too short; include the reason for each unreadable file.
- Put the highest-scoring eligible pairs first.
- Show highlighted matching passages side by side where possible.
- Preserve enough surrounding text for human review.
- Include a plain-language caveat that high similarity is a signal to inspect, not a conclusion.
- Never label a student or submission as guilty, plagiarized, or cheating.

## 10. Privacy and safety

- Process submissions locally by default.
- Do not send student work to an external service.
- Restrict server-side scans in the hosted public preview to fictional sample files included with the project.
- Reject hosted requests to scan arbitrary server folders. A browser-side file picker may compare selected files in the browser, without sending file contents to the server.
- Avoid collecting student names or other personal information beyond file names supplied by the teacher.
- Recommend using the tool only with appropriate school permission and handling reports as student work.
- Treat the report as sensitive educational information.

## 11. Success measures

- A teacher can launch the local browser interface using the README instructions and run the sample demo without preparing files.
- A teacher can scan a selected folder without sending files to an external service.
- A teacher can download a CSV summary of ranked pairs.
- A teacher can read the overview and start scans or the sample demo directly.
- A mentor can open the hosted preview and run the fictional sample without uploading real student work.
- A presenter can use the hosted browser picker and verify that selected file contents are not included in any request to the server.
- The similarity percentage is visible below each pair's evidence.
- Every eligible pair appears exactly once in the ranked report.
- Empty and short files are clearly excluded and explained.
- Highlighted text corresponds to text actually present in both files.
- A teacher can distinguish an inspection lead from a definitive conclusion.

## 12. Assumptions and open decisions

- The local Python tool supports folder paths. Hosted mode's server accepts only the bundled fictional sample scan; its browser UI can compare files selected by the presenter without uploading them.
- Browser-side scoring follows the Python sequence-matching approach; Unicode tokenization and case normalization may differ slightly for unusual text.
- The initial version supports text-like files, not Word or scanned PDF files.
- The default minimum length is 30 words; teachers may change it.
- Scores are heuristic and should not be treated as calibrated probabilities.
- Local mode binds only to localhost. Hosted demo mode binds to the web host's assigned port and accepts only the fictional sample scan.
