#!/usr/bin/env python3
"""Compare local text submissions and create a review-focused HTML report."""

from __future__ import annotations

import argparse
from datetime import datetime
from difflib import SequenceMatcher
from html import escape
from itertools import combinations
from pathlib import Path
import re
import sys

SUPPORTED_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".java", ".c", ".cpp", ".html", ".css"
}
WORD_RE = re.compile(r"\b[\w']+\b", re.UNICODE)


def word_tokens(text: str) -> list[str]:
    return [match.group(0).casefold() for match in WORD_RE.finditer(text)]


def highlight_shared(text: str, spans: list[tuple[int, int]]) -> str:
    """Escape original text and wrap matching character ranges in mark tags."""
    pieces: list[str] = []
    cursor = 0
    for start, end in spans:
        if start < cursor:
            start = cursor
        if end <= start:
            continue
        pieces.append(escape(text[cursor:start]))
        pieces.append("<mark>" + escape(text[start:end]) + "</mark>")
        cursor = end
    pieces.append(escape(text[cursor:]))
    return "".join(pieces)


def shared_spans(text: str, tokens: list[re.Match[str]], blocks: list[tuple[int, int, int]]) -> list[tuple[int, int]]:
    spans = []
    for i, j, size in blocks:
        if size:
            spans.append((tokens[i].start(), tokens[i + size - 1].end()))
    return spans


def compare(left_text: str, right_text: str, minimum_words: int) -> tuple[float, str, str] | None:
    left_tokens = list(WORD_RE.finditer(left_text))
    right_tokens = list(WORD_RE.finditer(right_text))
    if min(len(left_tokens), len(right_tokens)) < minimum_words:
        return None

    left_words = [m.group(0).casefold() for m in left_tokens]
    right_words = [m.group(0).casefold() for m in right_tokens]
    matcher = SequenceMatcher(None, left_words, right_words, autojunk=False)
    score = matcher.ratio() * 100
    blocks = [(a, b, size) for a, b, size in matcher.get_matching_blocks() if size >= 3]
    left_spans = shared_spans(left_text, left_tokens, blocks)
    right_spans = shared_spans(right_text, right_tokens, [(b, a, size) for a, b, size in blocks])
    return score, highlight_shared(left_text, left_spans), highlight_shared(right_text, right_spans)


def read_submissions(folder: Path) -> tuple[list[dict], list[tuple[str, str]], list[tuple[str, str]]]:
    submissions = []
    skipped = []
    empty = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
        if not path.is_file() or path.suffix.casefold() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            skipped.append((path.name, str(exc)))
            continue
        if not text.strip():
            empty.append((path.name, "Empty file"))
            continue
        submissions.append({"name": path.name, "text": text, "words": len(word_tokens(text))})
    return submissions, skipped, empty


def render_report(folder: Path, output: Path, minimum_words: int, submissions: list[dict],
                  skipped: list[tuple[str, str]], empty: list[tuple[str, str]], pairs: list[dict]) -> None:
    too_short = [item for item in submissions if item["words"] < minimum_words]

    def file_list(rows: list[tuple[str, str]], heading: str) -> str:
        if not rows:
            return ""
        items = "".join(f"<li><strong>{escape(name)}</strong>: {escape(reason)}</li>" for name, reason in rows)
        return f"<section><h2>{heading}</h2><ul>{items}</ul></section>"

    short_rows = [(item["name"], f"{item['words']} words; minimum is {minimum_words}") for item in too_short]
    result_cards = []
    for index, pair in enumerate(pairs, start=1):
        result_cards.append(
            f"<article class='pair'><h2>#{index}: {escape(pair['left']['name'])} and "
            f"{escape(pair['right']['name'])} <span class='score'>{pair['score']:.1f}%</span></h2>"
            f"<div class='columns'><section><h3>{escape(pair['left']['name'])}</h3><pre>{pair['left_html']}</pre></section>"
            f"<section><h3>{escape(pair['right']['name'])}</h3><pre>{pair['right_html']}</pre></section></div></article>"
        )
    if not result_cards:
        result_html = "<p>No eligible pairs to compare. Add more text submissions or lower the minimum word count.</p>"
    else:
        result_html = "".join(result_cards)

    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Assignment Similarity Report</title><style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1e293b;background:#f8fafc}}
h1{{color:#163b65}} .notice{{background:#fff7d6;border-left:5px solid #eab308;padding:1rem}} .pair,section{{background:white;border:1px solid #dbe3ec;border-radius:8px;padding:1rem;margin:1rem 0}}
.score{{float:right;color:#164e8a}} .columns{{display:grid;grid-template-columns:1fr 1fr;gap:1rem}} pre{{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 ui-monospace,monospace;background:#f8fafc;padding:.8rem;border-radius:5px}}
mark{{background:#ffe36e;color:#111}} .muted{{color:#475569}} @media(max-width:700px){{.columns{{grid-template-columns:1fr}}}}
</style></head><body><h1>Assignment Similarity Report</h1>
<p class="muted">Scanned folder: {escape(str(folder))}<br>Created: {escape(datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z'))}<br>Minimum length: {minimum_words} words<br>Supported formats: {escape(', '.join(sorted(SUPPORTED_EXTENSIONS)))}</p>
<p class="notice"><strong>Review aid only:</strong> A similarity score is not proof of copying or misconduct. Shared prompts, templates, quotations, and common wording can affect results. Review highlighted passages in context and make your own judgment.</p>
<section><h2>Scan summary</h2><p>{len(submissions)} readable non-empty file(s); {len(pairs)} ranked pair(s); {len(empty)} empty; {len(too_short)} too short; {len(skipped)} unreadable.</p></section>
    {file_list(skipped, "Unreadable files")}
{file_list(empty, "Empty files")}{file_list(short_rows, "Too short to score")}
<h2>Ranked pairs</h2>{result_html}</body></html>"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Rank local text submissions by similarity and create an HTML report.")
    parser.add_argument("folder", type=Path, help="Folder containing submissions (scanned one level deep)")
    parser.add_argument("--output", type=Path, default=Path("similarity_report.html"), help="HTML report path (default: ./similarity_report.html)")
    parser.add_argument("--min-words", type=int, default=30, help="Minimum words required in both files to score a pair (default: 30)")
    args = parser.parse_args()
    folder = args.folder.expanduser().resolve()
    if args.min_words < 1:
        parser.error("--min-words must be at least 1")
    if not folder.is_dir():
        print(f"Error: folder does not exist or is not a folder: {folder}", file=sys.stderr)
        return 2

    submissions, skipped, empty = read_submissions(folder)
    pairs = []
    for left, right in combinations(submissions, 2):
        result = compare(left["text"], right["text"], args.min_words)
        if result is None:
            continue
        score, left_html, right_html = result
        pairs.append({"left": left, "right": right, "score": score, "left_html": left_html, "right_html": right_html})
    pairs.sort(key=lambda pair: (-pair["score"], pair["left"]["name"].casefold(), pair["right"]["name"].casefold()))

    output = args.output.expanduser().resolve()
    try:
        render_report(folder, output, args.min_words, submissions, skipped, empty, pairs)
    except OSError as exc:
        print(f"Error: could not write report: {exc}", file=sys.stderr)
        return 2
    print(f"Scanned {len(submissions)} readable submission(s); ranked {len(pairs)} pair(s).")
    print(f"Report saved to: {output}")
    if skipped:
        print(f"Could not read {len(skipped)} file(s); see the report.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

