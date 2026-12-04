#!/usr/bin/env python3
"""Run a local browser interface for the Assignment Similarity Detector."""

from __future__ import annotations

from collections import OrderedDict
import csv
import io
import json
import os
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from pathlib import Path
from threading import Timer
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
import webbrowser

from similarity_detector import SUPPORTED_EXTENSIONS, compare, read_submissions


ROOT = Path(__file__).resolve().parent
SAMPLE_FOLDER = ROOT / "sample_submissions"
HOSTED_DEMO = os.environ.get("ASD_HOSTED_DEMO", "").strip().lower() in {"1", "true", "yes"}
MIN_WORDS_DEFAULT = 30
MAX_SAVED_SCANS = 5
SCAN_RESULTS: OrderedDict[str, dict] = OrderedDict()


BROWSER_SCAN_SCRIPT = r"""
(() => {
  const extensions = new Set(__SUPPORTED_EXTENSIONS__);
  const picker = document.getElementById('browser-files');
  const folderButton = document.getElementById('browser-choose-folder');
  const button = document.getElementById('browser-scan-button');
  const status = document.getElementById('browser-scan-status');
  const results = document.getElementById('browser-results');
  const minimumInput = document.getElementById('browser-minimum');
  const csvLink = document.getElementById('browser-csv');
  let csvUrl = '';
  let selectedFiles = [];
  let selectedFolderName = '';

  function html(value) {
    return String(value).replace(/[&<>\"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', "'": '&#39;'
    })[ch]);
  }
  function tokens(text) {
    const found = [];
    const pattern = /[\p{L}\p{N}_]+(?:'[\p{L}\p{N}_]+)*/gu;
    for (const match of text.matchAll(pattern)) {
      found.push({word: match[0].toLowerCase(), start: match.index, end: match.index + match[0].length});
    }
    return found;
  }
  function longestMatch(a, b, alo, ahi, blo, bhi, bPositions) {
    let bestI = alo, bestJ = blo, bestSize = 0;
    let previous = new Map();
    for (let i = alo; i < ahi; i += 1) {
      const current = new Map();
      for (const j of (bPositions.get(a[i]) || [])) {
        if (j < blo) continue;
        if (j >= bhi) break;
        const size = (previous.get(j - 1) || 0) + 1;
        current.set(j, size);
        if (size > bestSize) { bestI = i - size + 1; bestJ = j - size + 1; bestSize = size; }
      }
      previous = current;
    }
    while (bestI > alo && bestJ > blo && a[bestI - 1] === b[bestJ - 1]) { bestI -= 1; bestJ -= 1; bestSize += 1; }
    while (bestI + bestSize < ahi && bestJ + bestSize < bhi && a[bestI + bestSize] === b[bestJ + bestSize]) bestSize += 1;
    return [bestI, bestJ, bestSize];
  }
  function matchingBlocks(a, b) {
    const positions = new Map();
    b.forEach((word, index) => {
      if (!positions.has(word)) positions.set(word, []);
      positions.get(word).push(index);
    });
    const queue = [[0, a.length, 0, b.length]];
    const blocks = [];
    while (queue.length) {
      const [alo, ahi, blo, bhi] = queue.pop();
      const [i, j, size] = longestMatch(a, b, alo, ahi, blo, bhi, positions);
      if (!size) continue;
      if (alo < i && blo < j) queue.push([alo, i, blo, j]);
      if (i + size < ahi && j + size < bhi) queue.push([i + size, ahi, j + size, bhi]);
      blocks.push([i, j, size]);
    }
    blocks.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
    const merged = [];
    for (const block of blocks) {
      const last = merged[merged.length - 1];
      if (last && last[0] + last[2] === block[0] && last[1] + last[2] === block[1]) last[2] += block[2];
      else merged.push(block.slice());
    }
    return merged;
  }
  function highlighted(text, wordTokens, spans) {
    const useful = spans.filter(span => span[1] > span[0]).sort((a, b) => a[0] - b[0]);
    let cursor = 0;
    let result = '';
    for (const [start, end] of useful) {
      if (start < cursor) continue;
      result += html(text.slice(cursor, start)) + '<mark>' + html(text.slice(start, end)) + '</mark>';
      cursor = end;
    }
    return result + html(text.slice(cursor));
  }
  function compare(left, right, minimum) {
    if (Math.min(left.tokens.length, right.tokens.length) < minimum) return null;
    const a = left.tokens.map(token => token.word);
    const b = right.tokens.map(token => token.word);
    const blocks = matchingBlocks(a, b);
    const matched = blocks.reduce((sum, block) => sum + block[2], 0);
    const score = (2 * matched / (a.length + b.length)) * 100;
    const leftSpans = [], rightSpans = [];
    for (const [i, j, size] of blocks) {
      if (size < 3) continue;
      leftSpans.push([left.tokens[i].start, left.tokens[i + size - 1].end]);
      rightSpans.push([right.tokens[j].start, right.tokens[j + size - 1].end]);
    }
    return {score, leftHtml: highlighted(left.text, left.tokens, leftSpans), rightHtml: highlighted(right.text, right.tokens, rightSpans)};
  }
  function compareNames(a, b) {
    const left = a.toLowerCase(), right = b.toLowerCase();
    return left < right ? -1 : left > right ? 1 : 0;
  }
  function statusPanel(title, rows) {
    if (!rows.length) return '';
    return `<section class="status-block"><h3>${html(title)}</h3><ul>${rows.map(row => `<li><strong>${html(row[0])}</strong><span>${html(row[1])}</span></li>`).join('')}</ul></section>`;
  }
  function safeCsv(value) {
    let text = String(value);
    if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
  }
  function prepareCsv(pairs) {
    const rows = [['Rank', 'Submission A', 'Submission B', 'Similarity (%)']];
    pairs.forEach((pair, index) => rows.push([index + 1, safeCsv(pair.left.name), safeCsv(pair.right.name), pair.score.toFixed(1)]));
    const content = '\uFEFF' + rows.map(row => row.map(cell => typeof cell === 'number' ? cell : String(cell)).join(',')).join('\r\n');
    if (csvUrl) URL.revokeObjectURL(csvUrl);
    csvUrl = URL.createObjectURL(new Blob([content], {type: 'text/csv;charset=utf-8'}));
    csvLink.href = csvUrl;
    csvLink.hidden = pairs.length === 0;
  }
  function render(data, pairs, minimum, folderName) {
    const shortRows = data.submissions.filter(item => item.words < minimum).map(item => [item.name, `${item.words} words · minimum is ${minimum}`]);
    const total = data.submissions.length + data.empty.length + data.skipped.length;
    const pairCards = pairs.map((pair, index) => `<article class="pair-card"><div class="pair-heading"><span class="rank">PAIR ${String(index + 1).padStart(2, '0')}</span><span class="pair-files">${html(pair.left.name)} ↔ ${html(pair.right.name)}</span></div><div class="evidence-grid"><section class="evidence"><h4>${html(pair.left.name)}</h4><pre>${pair.leftHtml}</pre></section><section class="evidence"><h4>${html(pair.right.name)}</h4><pre>${pair.rightHtml}</pre></section></div><div class="score-row"><span>Similarity score</span><strong>${pair.score.toFixed(1)}<small>%</small></strong></div></article>`).join('');
    const content = pairCards || '<div class="empty-state"><span class="empty-mark">—</span><h3>No eligible pairs yet</h3><p>Select at least two readable submissions with enough words, or lower the minimum word count.</p></div>';
    results.innerHTML = `<section class="results" id="browser-results-panel" aria-live="polite"><div class="results-top"><div><span class="eyebrow">BROWSER SCAN COMPLETE</span><h2>Review results</h2><p class="scan-location">${html(folderName)}</p></div><a class="text-link" href="/scan">Start another scan <span aria-hidden="true">↗</span></a></div><div class="stats" aria-label="Scan summary"><div class="stat"><span>Files found</span><strong>${total}</strong></div><div class="stat"><span>Ranked pairs</span><strong>${pairs.length}</strong></div><div class="stat"><span>Need attention</span><strong>${data.empty.length + shortRows.length + data.skipped.length}</strong></div></div><div class="review-note"><span class="note-icon" aria-hidden="true">i</span><p><strong>Use this as a review aid.</strong> Similarity is not proof of copying. Review passages in context and make your own judgment.</p></div><div class="ranked-heading"><div><span class="eyebrow">EVIDENCE</span><h3>Most similar first</h3></div><span class="count-pill">${pairs.length} ${pairs.length === 1 ? 'pair' : 'pairs'}</span></div>${content}<div class="ranked-heading status-heading"><div><span class="eyebrow">FILE CHECK</span><h3>Submission status</h3></div></div><div class="status-grid">${statusPanel('Too short to compare', shortRows)}${statusPanel('Empty files', data.empty)}${statusPanel('Could not read', data.skipped)}</div></section>`;
    prepareCsv(pairs);
    results.hidden = false;
    results.scrollIntoView({behavior: 'auto', block: 'start'});
  }
  function setSelection(files, folderName = '') {
    selectedFiles = files;
    selectedFolderName = folderName;
    const chosen = selectedFiles;
    button.disabled = chosen.length === 0;
    status.textContent = chosen.length ? `${chosen.length} file(s) selected. Their contents stay in this browser.` : 'Choose a folder or files to begin.';
    results.hidden = true;
    results.replaceChildren();
    if (csvUrl) URL.revokeObjectURL(csvUrl);
    csvUrl = '';
    csvLink.hidden = true;
  }
  picker.addEventListener('change', () => {
    setSelection(Array.from(picker.files || []), (picker.files?.[0]?.webkitRelativePath || '').split('/')[0] || '');
  });
  folderButton.addEventListener('click', async () => {
    if (!('showDirectoryPicker' in window)) { picker.click(); return; }
    try {
      const directory = await window.showDirectoryPicker({mode: 'read'});
      const files = [];
      for await (const [name, handle] of directory.entries()) {
        if (handle.kind === 'file') files.push(await handle.getFile());
      }
      picker.value = '';
      setSelection(files, directory.name);
    } catch (error) {
      if (error.name !== 'AbortError') status.textContent = 'This browser could not open that folder. Use the file picker instead.';
    }
  });
  button.addEventListener('click', async () => {
    const chosen = selectedFiles;
    const minimum = Number.parseInt(minimumInput.value, 10);
    if (!chosen.length) { status.textContent = 'Choose a folder or files first.'; return; }
    if (!Number.isInteger(minimum) || minimum < 1 || minimum > 100000) { status.textContent = 'Minimum word count must be between 1 and 100,000.'; return; }
    const selected = chosen.filter(file => {
      const relative = file.webkitRelativePath || file.name;
      return relative.split('/').length <= 2 && extensions.has('.' + file.name.split('.').pop().toLowerCase());
    }).sort((a, b) => compareNames(a.name, b.name));
    const nestedCount = chosen.filter(file => (file.webkitRelativePath || file.name).split('/').length > 2).length;
    const data = {submissions: [], empty: [], skipped: []};
    button.disabled = true;
    button.textContent = 'Reading files…';
    results.hidden = true;
    document.querySelectorAll('section.results').forEach(section => { section.hidden = true; });
    status.textContent = `Reading ${selected.length} supported file(s) in this browser…`;
    try {
      for (let index = 0; index < selected.length; index += 1) {
        const file = selected[index];
        try {
          const text = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
          if (!text.trim()) data.empty.push([file.name, 'Empty file']);
          else {
            const fileTokens = tokens(text);
            data.submissions.push({name: file.name, text, tokens: fileTokens, words: fileTokens.length});
          }
        } catch (error) {
          data.skipped.push([file.name, 'Could not read as UTF-8 text']);
        }
        if (index % 12 === 11) {
          status.textContent = `Read ${index + 1} of ${selected.length} files in this browser…`;
          await new Promise(resolve => requestAnimationFrame(resolve));
        }
      }
      if (!selected.length) {
        status.textContent = 'No supported files found. Choose a folder with supported text files.';
        return;
      }
      const pairs = [];
      const totalPairs = data.submissions.length * (data.submissions.length - 1) / 2;
      let checked = 0;
      for (let i = 0; i < data.submissions.length; i += 1) {
        for (let j = i + 1; j < data.submissions.length; j += 1) {
          const match = compare(data.submissions[i], data.submissions[j], minimum);
          if (match) pairs.push({left: data.submissions[i], right: data.submissions[j], score: match.score, leftHtml: match.leftHtml, rightHtml: match.rightHtml});
          checked += 1;
          if (checked % 20 === 0) {
            status.textContent = `Compared ${checked} of ${totalPairs} pairs in this browser…`;
            await new Promise(resolve => requestAnimationFrame(resolve));
          }
        }
      }
      pairs.sort((a, b) => b.score - a.score || compareNames(a.left.name, b.left.name) || compareNames(a.right.name, b.right.name));
      const folderName = selectedFolderName || (selected[0].webkitRelativePath || '').split('/')[0] || `${selected.length} selected file(s)`;
      render(data, pairs, minimum, folderName + (nestedCount ? ` · nested files skipped: ${nestedCount}` : ''));
      status.textContent = `Finished comparing ${data.submissions.length} readable submission(s). File text remained in this browser.`;
    } catch (error) {
      status.textContent = 'The browser could not complete this scan. Try fewer or smaller text files.';
    } finally {
      button.disabled = false;
      button.textContent = 'Compare selected files';
    }
  });
})();
"""


def run_scan(folder: Path, minimum_words: int) -> dict:
    submissions, skipped, empty = read_submissions(folder)
    pairs = []
    for left, right in combinations(submissions, 2):
        result = compare(left["text"], right["text"], minimum_words)
        if result is None:
            continue
        score, left_html, right_html = result
        pairs.append({
            "left": left,
            "right": right,
            "score": score,
            "left_html": left_html,
            "right_html": right_html,
        })
    pairs.sort(key=lambda pair: (
        -pair["score"],
        pair["left"]["name"].casefold(),
        pair["right"]["name"].casefold(),
    ))
    return {
        "submissions": submissions,
        "skipped": skipped,
        "empty": empty,
        "pairs": pairs,
        "too_short": [item for item in submissions if item["words"] < minimum_words],
    }


def csv_safe(value: str) -> str:
    """Prevent spreadsheet apps from treating names as formulas."""
    text = str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def ranked_pairs_csv(data: dict) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("Rank", "Submission A", "Submission B", "Similarity (%)"))
    for rank, pair in enumerate(data["pairs"], 1):
        writer.writerow((
            rank,
            csv_safe(pair["left"]["name"]),
            csv_safe(pair["right"]["name"]),
            f"{pair['score']:.1f}",
        ))
    return buffer.getvalue().encode("utf-8-sig")


def render_overview() -> str:
    if HOSTED_DEMO:
        workspace_kicker = "BROWSER-LOCAL REVIEW"
        access_notes = (
            '<span class="note"><i class="note-dot" aria-hidden="true"></i> Selected files stay in your browser</span>'
            '<span class="note"><i class="note-dot" aria-hidden="true"></i> No file upload</span>'
        )
        folder_step_text = (
            "Choose a folder or files on your device. Their text is read in your browser and is not sent to the website."
        )
        privacy_note = (
            "<strong>Browser-only file reading.</strong> Selected file contents stay in browser memory; the hosted server receives only the fictional sample-demo requests. A score is not proof of copying."
        )
    else:
        workspace_kicker = "A LOCAL REVIEW WORKSPACE"
        access_notes = (
            '<span class="note"><i class="note-dot" aria-hidden="true"></i> Files stay on this computer</span>'
            '<span class="note"><i class="note-dot" aria-hidden="true"></i> No external upload</span>'
        )
        folder_step_text = "Select a folder of supported text submissions. Files stay on this computer."
        privacy_note = (
            "<strong>Local-only review.</strong> Student work is not uploaded. A similarity score is a signal to review, not proof of copying or misconduct."
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#e8f0f5"><title>ASD · Assignment Similarity Detector</title>
<style>
:root{{--ink:#192943;--muted:#5f6f7d;--blue:#3459ce;--deep:#2547ad;--mint:#16815f;--line:#dce5e9;--white:#fff;--serif:Georgia,'Times New Roman',serif;--sans:'Segoe UI',Tahoma,sans-serif}}
*{{box-sizing:border-box}}html,body{{min-height:100%;margin:0}}body{{min-height:100vh;background:#f2f5f5;color:var(--ink);font:15px/1.5 var(--sans)}}a{{color:inherit}}.overview{{min-height:100vh;display:grid;grid-template-columns:minmax(0,1.1fr) minmax(410px,.9fr)}}
.welcome{{position:relative;isolation:isolate;overflow:hidden;display:flex;align-items:center;padding:clamp(36px,7vw,100px);background:linear-gradient(138deg,#e5efff 0%,#dfefe9 53%,#d7e9e8 100%)}}.welcome::after{{content:"ASD";position:absolute;z-index:-1;right:-5vw;bottom:-.22em;color:#fff8;font:800 clamp(230px,34vw,510px)/.85 var(--sans);letter-spacing:-.11em;pointer-events:none;user-select:none}}
a:focus-visible,button:focus-visible{{outline:3px solid #e3a949;outline-offset:3px}}.skip-link{{position:absolute;left:-9999px;top:8px;z-index:3;padding:10px;background:white;color:var(--blue)}}.skip-link:focus{{left:8px}}
.welcome-inner{{width:min(630px,100%);margin:auto 0}}.brand{{display:flex;align-items:center;gap:14px;margin-bottom:clamp(56px,11vh,120px)}}.brand-square{{width:48px;height:48px;display:grid;place-items:center;border-radius:5px;background:var(--blue);color:white;font-size:13px;font-weight:800;letter-spacing:-.04em;box-shadow:0 7px 18px #3459ce35}}.brand-title{{font-size:14px;font-weight:750;letter-spacing:.01em}}.brand-subtitle{{margin-top:3px;color:#52677b;font-size:11px;letter-spacing:.03em}}
.eyebrow{{display:block;margin-bottom:14px;color:var(--mint);font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase}}h1{{max-width:650px;margin:0 0 18px;font:500 clamp(44px,6.1vw,76px)/.99 var(--serif);letter-spacing:-.055em}}.welcome-copy{{max-width:510px;margin:0;color:#4a5b6d;font-size:clamp(15px,1.5vw,18px);line-height:1.7}}.welcome-actions{{display:flex;flex-wrap:wrap;gap:12px;margin-top:29px}}.action-primary,.action-secondary{{min-height:46px;display:inline-flex;align-items:center;justify-content:center;gap:10px;padding:0 17px;border-radius:5px;font-size:13px;font-weight:750;text-decoration:none;transition:background .18s,transform .18s,box-shadow .18s}}.action-primary{{border:1px solid var(--blue);background:var(--blue);color:#fff;box-shadow:0 8px 20px #3459ce2b}}.action-primary:hover{{background:var(--deep);transform:translateY(-1px);box-shadow:0 11px 23px #3459ce36}}.action-secondary{{border:1px solid #9eb4ba;background:#ffffff6b;color:#20364c;cursor:pointer}}.action-secondary:hover{{background:#fff;transform:translateY(-1px)}}.welcome-notes{{display:flex;flex-wrap:wrap;gap:18px 24px;margin-top:clamp(40px,8vh,88px);padding-top:18px;border-top:1px solid #385c6d26;color:#40576b;font-size:11px;font-weight:650}}.note{{display:flex;align-items:center;gap:8px}}.note-dot{{width:8px;height:8px;border-radius:50%;background:var(--mint)}}.human-note{{max-width:520px;margin-top:15px;color:#536879;font-size:12px}}
.how-side{{display:grid;place-items:center;padding:clamp(24px,5vw,72px);background:#f8fafb}}.how-card{{width:min(470px,100%);padding:clamp(26px,4vw,42px);border:1px solid #e1e8eb;border-radius:9px;background:var(--white);box-shadow:0 18px 60px #23405312}}.card-kicker{{color:var(--blue);font-size:10px;font-weight:800;letter-spacing:.15em;text-transform:uppercase}}.how-card h2{{margin:10px 0 7px;font:500 31px/1.15 var(--serif);letter-spacing:-.025em}}.card-copy{{margin:0;color:var(--muted);font-size:13px}}.steps{{display:grid;gap:16px;margin:26px 0 25px;padding:0;list-style:none}}.step-row{{display:grid;grid-template-columns:31px 1fr;gap:12px;align-items:start}}.step-number{{width:29px;height:29px;display:grid;place-items:center;border:1px solid #c7d4f4;border-radius:50%;background:#f2f5ff;color:var(--blue);font-size:11px;font-weight:800}}.step-row h3{{margin:1px 0 3px;font-size:13px}}.step-row p{{margin:0;color:var(--muted);font-size:12px;line-height:1.5}}.see-box{{padding:16px 17px;border-radius:6px;background:#f2f7f5}}.see-box h3{{margin:0 0 10px;font:500 18px var(--serif)}}.see-list{{display:grid;gap:8px;margin:0;padding:0;list-style:none;color:#455d57;font-size:11px}}.see-list li{{display:flex;gap:8px;align-items:flex-start}}.see-list li::before{{content:"✓";color:var(--mint);font-weight:800}}.local-note{{display:flex;gap:10px;margin-top:17px;padding-top:15px;border-top:1px solid #e5eceb;color:#526775;font-size:11px;line-height:1.55}}.local-mark{{flex:none;width:20px;height:20px;display:grid;place-items:center;border-radius:50%;background:#e2f2e8;color:var(--mint);font-weight:800}}
@media(max-width:900px){{.overview{{grid-template-columns:minmax(0,1fr) minmax(350px,.85fr)}}.welcome{{padding:44px}}}}@media(max-width:720px){{.overview{{grid-template-columns:1fr}}.welcome{{min-height:640px;padding:34px 26px}}.welcome::after{{right:-10vw;bottom:-.1em;font-size:65vw}}.brand{{margin-bottom:54px}}.welcome-notes{{margin-top:38px}}.how-side{{padding:28px 18px 42px}}.how-card{{width:min(520px,100%)}}}}@media(max-width:390px){{.welcome{{min-height:590px}}.welcome-actions{{align-items:stretch;flex-direction:column}}.action-primary,.action-secondary{{width:100%}}.welcome-notes{{gap:12px 16px}}}}@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{scroll-behavior:auto!important;transition:none!important}}}}
</style></head><body><a class="skip-link" href="#how-it-works">Skip to how it works</a>
<main class="overview"><section class="welcome" aria-labelledby="welcome-title"><div class="welcome-inner">
<div class="brand"><span class="brand-square" aria-hidden="true">ASD</span><div><div class="brand-title">ASD</div><div class="brand-subtitle">Assignment Similarity Detector</div></div></div>
<span class="eyebrow">{workspace_kicker}</span><h1 id="welcome-title">Welcome to a clearer review.</h1>
<p class="welcome-copy">Find shared passages across assignment submissions, compare them side by side, and keep the final judgment in human hands.</p>
<div class="welcome-actions"><a class="action-primary" href="/scan">Open the scanner <span aria-hidden="true">→</span></a><form method="post" action="/scan"><input type="hidden" name="mode" value="demo"><input type="hidden" name="minimum" value="{MIN_WORDS_DEFAULT}"><button class="action-secondary" type="submit">Run sample demo <span aria-hidden="true">↗</span></button></form></div>
<div class="welcome-notes">{access_notes}</div>
<p class="human-note"><strong>Human review matters.</strong> Similarity scores point to passages worth a closer look; they are not proof of copying or misconduct.</p>
</div></section>
<aside class="how-side" id="how-it-works" aria-labelledby="how-title"><section class="how-card">
<span class="card-kicker">HOW IT WORKS</span><h2 id="how-title">From folder to focused review</h2><p class="card-copy">Three quick steps make a large set of submissions easier to review.</p>
<ol class="steps"><li class="step-row"><span class="step-number">01</span><div><h3>{'Choose files in your browser' if HOSTED_DEMO else 'Choose a folder'}</h3><p>{folder_step_text}</p></div></li><li class="step-row"><span class="step-number">02</span><div><h3>Compare and rank pairs</h3><p>The tool compares each eligible pair and lists the closest matches first.</p></div></li><li class="step-row"><span class="step-number">03</span><div><h3>Inspect the highlights</h3><p>Read shared passages side by side, then decide what deserves a closer look.</p></div></li></ol>
<div class="see-box"><h3>What you’ll see</h3><ul class="see-list"><li>Matching passages highlighted in context</li><li>Empty and very short files clearly set aside</li><li>A ranked list and downloadable pair summary</li></ul></div>
<div class="local-note"><span class="local-mark" aria-hidden="true">i</span><span>{privacy_note}</span></div>
</section></aside></main></body></html>"""


def render_status(title: str, rows: list[tuple[str, str]]) -> str:
    if not rows:
        return ""
    contents = "".join(
        f"<li><strong>{escape(name)}</strong><span>{escape(reason)}</span></li>"
        for name, reason in rows
    )
    return f"<section class='status-block'><h3>{escape(title)}</h3><ul>{contents}</ul></section>"


def render_page(folder_value: str = "", minimum_words: int = MIN_WORDS_DEFAULT,
                result: dict | None = None, error: str = "", demo: bool = False) -> str:
    safe_folder = escape(folder_value, quote=True)
    alert = f"<div class='alert' role='alert'>{escape(error)}</div>" if error else ""
    result_section = ""
    if result is not None:
        result_data = result["data"]
        submissions = result_data["submissions"]
        pairs = result_data["pairs"]
        skipped = result_data["skipped"]
        empty = result_data["empty"]
        too_short = result_data["too_short"]
        total_files = len(submissions) + len(empty) + len(skipped)
        label = "Sample folder" if demo else result["folder"]
        cards = []
        for rank, pair in enumerate(pairs, 1):
            cards.append(
                "<article class='pair-card'>"
                f"<div class='pair-heading'><span class='rank'>PAIR {rank:02d}</span>"
                f"<span class='pair-files'>{escape(pair['left']['name'])} <span aria-hidden='true'>↔</span> {escape(pair['right']['name'])}</span></div>"
                "<div class='evidence-grid'>"
                f"<section class='evidence'><h4>{escape(pair['left']['name'])}</h4><pre>{pair['left_html']}</pre></section>"
                f"<section class='evidence'><h4>{escape(pair['right']['name'])}</h4><pre>{pair['right_html']}</pre></section>"
                "</div>"
                f"<div class='score-row'><span>Similarity score</span><strong>{pair['score']:.1f}<small>%</small></strong></div>"
                "</article>"
            )
        pair_content = "".join(cards) or (
            "<div class='empty-state'><span class='empty-mark'>—</span>"
            "<h3>No eligible pairs yet</h3><p>Add at least two readable submissions with enough words, "
            "or lower the minimum word count.</p></div>"
        )
        short_rows = [
            (item["name"], f"{item['words']} words · minimum is {minimum_words}")
            for item in too_short
        ]
        pair_label = "pair" if len(pairs) == 1 else "pairs"
        scan_id = escape(result["scan_id"], quote=True)
        export_button = f"<a class='export-button' href='/download.csv?scan={scan_id}'>Download ranked pairs · CSV <span aria-hidden='true'>↓</span></a>" if pairs else ""
        result_section = f"""
        <section class="results" id="results" aria-live="polite">
          <div class="results-top"><div><span class="eyebrow">SCAN COMPLETE</span>
            <h2>{'Sample results' if demo else 'Review results'}</h2>
            <p class="scan-location">{escape(label)}</p></div>
            <div class="result-actions">{export_button}<a class="text-link" href="/scan">Start another scan <span aria-hidden="true">↗</span></a></div></div>
          <div class="stats" aria-label="Scan summary">
            <div class="stat"><span>Files found</span><strong>{total_files}</strong></div>
            <div class="stat"><span>Ranked pairs</span><strong>{len(pairs)}</strong></div>
            <div class="stat"><span>Need attention</span><strong>{len(empty) + len(too_short) + len(skipped)}</strong></div>
          </div>
          <div class="review-note"><span class="note-icon" aria-hidden="true">i</span>
            <p><strong>Use this as a review aid.</strong> A high score is not proof of copying. Shared prompts,
            templates, quotations, and common wording can affect results. Review passages in context and make your own judgment.</p></div>
          <div class="ranked-heading" id="evidence"><div><span class="eyebrow">EVIDENCE</span><h3>Most similar first</h3></div>
            <span class="count-pill">{len(pairs)} {pair_label}</span></div>
          {pair_content}
          <div class="ranked-heading status-heading" id="file-status"><div><span class="eyebrow">FILE CHECK</span><h3>Submission status</h3></div></div>
          <div class="status-grid">
            {render_status('Too short to compare', short_rows)}
            {render_status('Empty files', empty)}
            {render_status('Could not read', skipped)}
          </div>
        </section>"""

    formats = ", ".join(sorted(SUPPORTED_EXTENSIONS))
    browser_results_markup = ""
    browser_script = ""
    if HOSTED_DEMO:
        scan_panel = f"""
        <section class="scan-panel browser-scan-panel" aria-label="Scan files in this browser">
          <div class="panel-heading"><div><span class="eyebrow">YOUR BROWSER</span><h2>Choose a folder to scan</h2></div><span class="step">PRIVATE BY DESIGN</span></div>
          <p class="browser-local-note"><strong>Your files stay in this browser.</strong> Their contents are read on your device and are never sent to this website.</p>
          <button class="primary folder-button" id="browser-choose-folder" type="button">Choose a folder <span aria-hidden="true">→</span></button>
          <label for="browser-files">Or choose multiple files</label><input id="browser-files" type="file" multiple accept=".txt,.md,.py,.js,.ts,.java,.c,.cpp,.html,.css">
          <div class="form-foot"><span>Supported text files only</span><label class="min-words" for="browser-minimum">Minimum words <input id="browser-minimum" type="number" min="1" max="100000" value="30"></label></div>
          <button class="primary browser-scan-button" id="browser-scan-button" type="button" disabled>Compare selected files <span aria-hidden="true">→</span></button>
          <p class="format-note">Looks for {escape(formats)} in the selected folder. Files inside subfolders are skipped.</p>
          <p class="browser-status" id="browser-scan-status" role="status" aria-live="polite">Choose a folder or files to begin.</p>
          <a class="export-button browser-csv" id="browser-csv" href="#" download="asd-ranked-pairs.csv" hidden>Download ranked pairs · CSV <span aria-hidden="true">↓</span></a>
        </section>"""
        sample_description = (
            "Run the bundled fictional examples through the hosted sample demo."
        )
        browser_results_markup = '<div id="browser-results" hidden aria-live="polite"></div>'
        browser_script = "<script>" + BROWSER_SCAN_SCRIPT.replace(
            "__SUPPORTED_EXTENSIONS__", json.dumps(sorted(SUPPORTED_EXTENSIONS))
        ) + "</script>"
    else:
        scan_panel = f"""
        <form class="scan-panel" method="post" action="/scan" onsubmit="const b=this.querySelector('button[type=submit]');b.disabled=true;b.textContent='Scanning…';">
        <div class="panel-heading"><div><span class="eyebrow">YOUR SUBMISSIONS</span><h2>Choose a folder to scan</h2></div><span class="step">01 / SCAN</span></div>
        <label for="folder">Folder location</label><div class="path-wrap"><input id="folder" name="folder" type="text" value="{safe_folder}" placeholder="Example: C:\\School\\History essays" autocomplete="off" required><button class="primary" type="submit">Scan folder <span aria-hidden="true">→</span></button></div>
        <div class="form-foot"><span>Files stay on this computer and are never uploaded.</span><label class="min-words" for="minimum">Minimum words <input id="minimum" name="minimum" type="number" min="1" max="100000" value="{minimum_words}"></label></div>
        <p class="format-note">Looks for {escape(formats)} files directly inside this folder.</p></form>"""
        sample_description = (
            "See a complete scan with fictional student work, a clear match, and short-file handling."
        )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f2f4fa"><title>ASD · Assignment Similarity Detector</title>
<style>
:root{{--paper:#f4f7fb;--surface:#ffffff;--ink:#18223b;--muted:#66718a;--line:#dce4e8;--teal:#15805b;--teal-dark:#0d5e43;--blue:#3158ce;--amber:#f7c46d;--soft-teal:#e7f4ed;--red:#a53a4b;--serif:Georgia,'Times New Roman',serif;--sans:'Segoe UI',Tahoma,sans-serif}}
*{{box-sizing:border-box}}html{{scroll-behavior:auto}}body{{margin:0;background:var(--paper);color:var(--ink);font:15px/1.55 var(--sans)}}
a{{color:inherit}}.shell{{max-width:1120px;margin:0 auto;padding:0 36px}}.topbar{{position:sticky;top:0;z-index:10;height:72px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;background:#f4f7fbee}}
.brand{{display:flex;gap:11px;align-items:center;text-decoration:none;font-weight:700;letter-spacing:-.02em}}.brand-mark{{display:grid;place-items:center;width:42px;height:42px;background:var(--blue);color:#fff;border-radius:5px;font:800 12px var(--sans);letter-spacing:-.06em}}.brand-name{{display:flex;flex-direction:column;line-height:1.15}}.brand-name strong{{font-size:13px;letter-spacing:.01em}}.brand-name small{{margin-top:3px;color:var(--muted);font-size:10px;font-weight:500;letter-spacing:.03em}}
.header-actions{{display:flex;align-items:center;gap:20px}}.local-tag{{display:flex;align-items:center;gap:8px;color:#465474;font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase}}.local-dot{{width:8px;height:8px;background:#5973dc;border-radius:50%;box-shadow:0 0 0 4px #e1e7ff}}
main{{padding:54px 0 76px}}.intro{{display:grid;grid-template-columns:1.1fr .9fr;gap:44px;align-items:end;margin-bottom:38px}}.eyebrow{{display:block;color:var(--teal);font-size:11px;font-weight:750;letter-spacing:.13em;text-transform:uppercase}}
h1,h2,h3,p{{margin-top:0}}h1{{max-width:630px;margin:12px 0 12px;font:500 clamp(38px,5vw,57px)/1.04 var(--serif);letter-spacing:-.045em}}.intro-copy{{max-width:540px;margin-bottom:0;color:var(--muted);font-size:16px}}
.principle{{border-left:2px solid var(--amber);padding:4px 0 4px 18px;color:#45525b;font:italic 16px/1.5 var(--serif)}}
.workspace{{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:20px;align-items:stretch}}.scan-panel,.demo-panel{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:25px 27px;box-shadow:0 7px 22px #26392c08}}
.panel-heading{{display:flex;justify-content:space-between;gap:20px;align-items:flex-start;margin-bottom:23px}}.panel-heading h2{{margin:3px 0 0;font:500 25px/1.2 var(--serif);letter-spacing:-.025em}}.step{{color:#829087;font-size:12px;font-weight:700;letter-spacing:.1em}}
label{{display:block;margin-bottom:8px;font-size:13px;font-weight:700}}.path-wrap{{display:flex;gap:10px}}input[type=text],input[type=number],input[type=file]{{width:100%;min-width:0;border:1px solid #cbd4ce;border-radius:6px;background:#fff;padding:12px 14px;font:14px var(--sans);color:var(--ink);outline:none;transition:border .18s,box-shadow .18s}}
input:focus{{border-color:var(--teal);box-shadow:0 0 0 3px #146b6522}}input::placeholder{{color:#95a09b}}button{{font:700 13px var(--sans);cursor:pointer;transition:background .16s,transform .16s,border-color .16s}}button:focus-visible,a:focus-visible{{outline:3px solid #d09d2e;outline-offset:3px}}
.primary{{flex:none;border:0;border-radius:6px;background:var(--teal);color:#fff;padding:0 18px;min-height:44px}}.primary:hover{{background:var(--teal-dark);transform:translateY(-1px)}}.form-foot{{display:flex;justify-content:space-between;align-items:center;gap:18px;margin-top:13px;color:var(--muted);font-size:12px}}.min-words{{display:flex;align-items:center;gap:8px;white-space:nowrap}}.min-words input{{width:66px;padding:7px 9px}}
.demo-panel{{position:relative;overflow:hidden;background:#e7eaff;display:flex;flex-direction:column;justify-content:space-between}}.demo-panel:after{{content:'A';position:absolute;right:15px;top:-42px;color:#d9defa;font:200px/.9 var(--serif);pointer-events:none}}.demo-panel>*{{position:relative;z-index:1}}.demo-icon{{width:36px;height:36px;display:grid;place-items:center;border:1px solid #bdc8f4;border-radius:50%;color:var(--teal);font:20px var(--serif)}}.demo-panel h2{{margin:23px 0 8px;font:500 23px/1.15 var(--serif)}}.demo-panel p{{margin:0 0 22px;color:#505c7a;font-size:13px}}.secondary{{width:100%;min-height:43px;border:1px solid #9aa8eb;border-radius:6px;background:transparent;color:var(--teal-dark)}}.secondary:hover{{background:#d9dfff}}
.format-note{{margin:14px 0 0;color:#738079;font-size:11px}}.browser-local-note{{margin:0 0 15px;padding:12px 14px;border-left:3px solid var(--teal);border-radius:4px;background:#eaf5ef;color:#3d5e4f;font-size:12px}}.folder-button{{min-height:42px;margin-bottom:17px;padding:0 15px}}.browser-scan-panel label{{margin-top:6px}}.browser-scan-button{{margin-top:15px}}.browser-scan-button:disabled{{background:#a8b8d7;cursor:not-allowed;transform:none}}.browser-status{{min-height:21px;margin:10px 0 0;color:#52647b;font-size:12px}}.browser-csv{{margin-top:10px}}.browser-scan-panel input[type=file]{{padding:9px 10px;font-size:12px}}.alert{{margin:0 0 18px;border:1px solid #e4b8af;border-radius:6px;background:#fff4f1;color:var(--red);padding:12px 15px;font-size:13px}}
.results{{margin-top:46px;scroll-margin-top:92px}}#evidence,#file-status{{scroll-margin-top:92px}}.results-top,.ranked-heading{{display:flex;justify-content:space-between;align-items:end;gap:20px}}.results-top h2{{margin:4px 0 0;font:500 32px var(--serif);letter-spacing:-.03em}}.scan-location{{margin:3px 0 0;color:var(--muted);font-size:13px}}.text-link{{color:var(--teal);font-size:13px;font-weight:700;text-decoration:none}}.text-link:hover{{text-decoration:underline}}
.stats{{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid var(--line);background:var(--surface);border-radius:8px;margin:22px 0 15px}}.stat{{padding:15px 20px;border-right:1px solid var(--line)}}.stat:last-child{{border:0}}.stat span{{display:block;color:var(--muted);font-size:12px}}.stat strong{{display:block;margin-top:2px;font:500 27px var(--serif)}}
.review-note{{display:flex;gap:12px;align-items:flex-start;background:#fff8df;border:1px solid #eadba9;border-radius:7px;padding:13px 16px;color:#57513d}}.review-note p{{margin:0;font-size:13px}}.review-note strong{{color:#403a2a}}.note-icon{{flex:none;display:grid;place-items:center;width:21px;height:21px;border-radius:50%;background:var(--amber);font:700 13px var(--serif)}}
.ranked-heading{{margin:34px 0 12px}}.ranked-heading h3{{margin:3px 0 0;font:500 24px var(--serif)}}.count-pill{{padding:4px 10px;border-radius:20px;background:var(--soft-teal);color:var(--teal-dark);font-size:11px;font-weight:700}}
.pair-card{{margin:12px 0 16px;border:1px solid var(--line);border-radius:8px;background:var(--surface);overflow:hidden}}
.pair-heading{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:11px 17px;border-bottom:1px solid var(--line);background:#f9faff}}.rank{{flex:none;color:var(--teal);font-size:10px;font-weight:800;letter-spacing:.12em}}.pair-files{{color:#4c5771;font-size:12px;font-weight:650;text-align:right;overflow-wrap:anywhere}}.evidence-grid{{display:grid;grid-template-columns:1fr 1fr;gap:0}}.evidence{{min-width:0;padding:15px 17px}}.evidence+.evidence{{border-left:1px solid var(--line)}}.evidence h4{{margin:0 0 10px;font-size:12px;color:#46516b}}pre{{max-height:270px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;margin:0;padding:12px;border-radius:5px;background:#f5f6fb;color:#34415a;font:12px/1.65 'Cascadia Code',Consolas,monospace;scrollbar-color:#abb5d7 #f5f6fb;scrollbar-width:thin}}mark{{background:var(--amber);color:#282c25;padding:1px 1px;border-radius:2px}}.score-row{{display:flex;align-items:center;justify-content:space-between;padding:13px 18px;border-top:1px solid var(--line);background:#f9faff;color:#57627b;font-size:12px}}.score-row strong{{color:var(--teal-dark);font:600 23px var(--serif)}}.score-row small{{margin-left:2px;font:700 11px var(--sans)}}
.status-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:14px}}.status-block{{border:1px solid var(--line);background:#f9f9f4;border-radius:7px;padding:14px 16px}}.status-block h3{{margin:0 0 8px;font-size:12px;color:#52615a}}.status-block ul{{list-style:none;padding:0;margin:0}}.status-block li{{padding:7px 0;border-top:1px solid #e8ebe5;font-size:12px}}.status-block li span{{display:block;color:var(--muted);font-size:11px}}
.empty-state{{padding:34px 20px;text-align:center;border:1px dashed #c8d2cb;border-radius:8px;background:#fbfcf8}}.empty-mark{{color:#9cac9f;font:32px var(--serif)}}.empty-state h3{{margin:7px 0 4px;font:500 20px var(--serif)}}.empty-state p{{margin:0;color:var(--muted);font-size:13px}}
footer{{border-top:1px solid var(--line);padding:18px 0 25px;color:#768079;font-size:11px}}footer .shell{{display:flex;justify-content:space-between;gap:20px}}
@media(max-width:760px){{.shell{{padding:0 20px}}main{{padding-top:35px}}.intro{{grid-template-columns:1fr;gap:16px;margin-bottom:25px}}.principle{{max-width:500px}}.workspace{{grid-template-columns:1fr}}.demo-panel{{min-height:200px}}}}
@media(max-width:540px){{.shell{{padding:0 15px}}.topbar{{height:62px}}.header-actions{{gap:8px}}.local-tag{{font-size:0}}.brand-name small{{display:none}}.header-demo{{padding:8px 9px}}.intro-copy{{font-size:14px}}.scan-panel,.demo-panel{{padding:19px}}.path-wrap{{flex-direction:column}}.primary{{min-height:44px}}.form-foot{{align-items:flex-start;flex-direction:column;gap:9px}}.results-top{{align-items:flex-start}}.results-top h2{{font-size:28px}}.stats{{grid-template-columns:1fr 1fr}}.stat{{padding:12px 14px;border-bottom:1px solid var(--line)}}.stat:nth-child(2){{border-right:0}}.stat:last-child{{grid-column:span 2;border-bottom:0}}.evidence-grid{{grid-template-columns:1fr}}.evidence+.evidence{{border-left:0;border-top:1px solid var(--line)}}footer .shell{{flex-direction:column;gap:5px}}}}
@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{scroll-behavior:auto!important;animation:none!important;transition:none!important}}}}
.scroll-meter{{position:fixed;z-index:20;top:0;left:0;height:3px;width:0;background:var(--blue)}}.header-demo{{border:0;border-radius:5px;background:var(--blue);color:white;padding:9px 12px;font-size:11px;font-weight:700}}.header-demo:hover{{background:#2447b5}}.overview-link{{color:var(--blue);font-size:11px;font-weight:750;text-decoration:none}}.overview-link:hover{{text-decoration:underline}}.export-button{{display:inline-flex;align-items:center;gap:8px;border:1px solid #aeb9ec;border-radius:5px;padding:9px 12px;background:#f5f6ff;color:var(--teal-dark);font-size:12px;font-weight:700;text-decoration:none}}.export-button:hover{{background:#e8ebff}}.result-actions{{display:flex;align-items:center;gap:16px;flex-wrap:wrap;justify-content:flex-end}}.status-heading{{margin-bottom:9px}}.to-top{{position:fixed;right:22px;bottom:22px;z-index:8;width:42px;height:42px;border:1px solid #c7cfe6;border-radius:50%;background:#fff;color:var(--teal-dark);box-shadow:0 4px 18px #1c2d3b1a;opacity:0;pointer-events:none;transform:translateY(8px);transition:.2s}}.to-top.visible{{opacity:1;pointer-events:auto;transform:translateY(0)}}.to-top:hover{{background:#e9edff}}
</style></head><body>
<div class="scroll-meter" id="scroll-meter" aria-hidden="true"></div>
<header class="topbar shell"><a class="brand" href="/" aria-label="ASD home"><span class="brand-mark" aria-hidden="true">ASD</span><span class="brand-name"><strong>ASD</strong><small>Assignment Similarity Detector</small></span></a>
<div class="header-actions"><span class="local-tag"><i class="local-dot" aria-hidden="true"></i> {'Hosted demo' if HOSTED_DEMO else 'Local only'}</span><a class="overview-link" href="/">Overview</a><form method="post" action="/scan"><input type="hidden" name="mode" value="demo"><input type="hidden" name="minimum" value="{MIN_WORDS_DEFAULT}"><button class="header-demo" type="submit">Demo sample</button></form></div></header>
<main class="shell"><section class="intro"><div><span class="eyebrow">SUBMISSION REVIEW WORKSPACE</span><h1>Compare submissions.<br>Review shared passages.</h1><p class="intro-copy">Find similar passages across student work, then review the evidence in context.</p></div>
<p class="principle">“A similarity score points to a passage worth reviewing. A person decides what it means.”</p></section>
{alert}
<section class="workspace" aria-label="Start a submission scan">{scan_panel}
<form class="demo-panel" method="post" action="/scan" onsubmit="const b=this.querySelector('button');b.disabled=true;b.textContent='Preparing demo…';">
<div><span class="demo-icon" aria-hidden="true">✳</span><h2>Show me a sample</h2><p>{sample_description}</p></div>
<input type="hidden" name="mode" value="demo"><input type="hidden" name="minimum" value="{MIN_WORDS_DEFAULT}"><button class="secondary" type="submit">Run sample demo <span aria-hidden="true">→</span></button></form></section>
{browser_results_markup}
{result_section}
</main><footer><div class="shell"><span>ASD · Assignment Similarity Detector</span><span>Similarity is a signal for human review, not a verdict.</span></div></footer>
<button class="to-top" id="to-top" type="button" aria-label="Back to top" title="Back to top" onclick="window.scrollTo({{top:0,behavior:'auto'}})">↑</button>
<script>
const meter=document.getElementById('scroll-meter');const topButton=document.getElementById('to-top');
function updateScroll(){{const max=document.documentElement.scrollHeight-window.innerHeight;meter.style.width=(max>0?window.scrollY/max*100:0)+'%';topButton.classList.toggle('visible',window.scrollY>420)}}
window.addEventListener('scroll',updateScroll,{{passive:true}});window.addEventListener('resize',updateScroll);updateScroll();
if(document.getElementById('results')){{document.getElementById('results').scrollIntoView({{behavior:'auto',block:'start'}})}}
</script>
{browser_script}
</body></html>"""


class DetectorHandler(BaseHTTPRequestHandler):
    server_version = "ASD/1.0"

    def log_message(self, format: str, *args) -> None:
        print("[web] " + format % args)

    def send_html(self, document: str, status: int = 200) -> None:
        payload = document.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def send_csv(self, payload: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="asd-ranked-pairs.csv"')
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        request = urlsplit(self.path)
        if request.path == "/download.csv":
            scan_id = parse_qs(request.query).get("scan", [""])[0]
            scan = SCAN_RESULTS.get(scan_id)
            if not scan or not scan["data"]["pairs"]:
                self.send_html(render_page(error="That scan is no longer available. Run it again to download its CSV."), 404)
                return
            self.send_csv(ranked_pairs_csv(scan["data"]))
            return
        if request.path == "/":
            self.send_html(render_overview())
            return
        if request.path == "/scan":
            self.send_html(render_page())
            return
        if request.path not in ("/", "/?"):
            self.send_html(render_page(error="That page could not be found. Return to the home page to start a scan."), 404)
            return
        self.send_html(render_page())

    def do_POST(self) -> None:
        if self.path != "/scan":
            self.send_html(render_page(error="That scan page could not be found."), 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 8192:
                raise ValueError("The form could not be read. Return and try again.")
            body = self.rfile.read(length).decode("utf-8")
            fields = parse_qs(body, keep_blank_values=True, max_num_fields=8)
            mode = fields.get("mode", [""])[0]
            minimum_words = int(fields.get("minimum", [str(MIN_WORDS_DEFAULT)])[0])
            if not 1 <= minimum_words <= 100000:
                raise ValueError("Minimum word count must be between 1 and 100,000.")
            if HOSTED_DEMO and mode != "demo":
                self.send_html(render_page(error="The hosted server does not accept folder paths or file uploads. Use the browser-side folder or file picker, or run the app locally for path-based scans."), 403)
                return
            if mode == "demo":
                folder = SAMPLE_FOLDER
                folder_value = ""
            else:
                folder_value = fields.get("folder", [""])[0].strip()
                if not folder_value:
                    raise ValueError("Enter the folder location, or choose the sample demo.")
                folder = Path(folder_value).expanduser()
                if not folder.is_dir():
                    raise ValueError("That folder could not be found. Check the location and try again.")
            data = run_scan(folder, minimum_words)
            scan_id = uuid4().hex
            result = {"data": data, "folder": str(folder.resolve()), "scan_id": scan_id}
            SCAN_RESULTS[scan_id] = result
            while len(SCAN_RESULTS) > MAX_SAVED_SCANS:
                SCAN_RESULTS.popitem(last=False)
            self.send_html(render_page(folder_value, minimum_words, result, demo=(mode == "demo")))
        except (ValueError, UnicodeError) as exc:
            self.send_html(render_page(error=str(exc)))
        except OSError:
            self.send_html(render_page(error="The folder could not be read. Check its permissions and try again."))
        except Exception:
            self.send_html(render_page(error="The scan ran into a problem. Check the folder and try again."), 500)


def main() -> None:
    host = "0.0.0.0" if HOSTED_DEMO else "127.0.0.1"
    port = int(os.environ.get("PORT", "10000")) if HOSTED_DEMO else 0
    server = ThreadingHTTPServer((host, port), DetectorHandler)
    if HOSTED_DEMO:
        print("Assignment Similarity Detector hosted sample demo is ready.")
        print(f"Listening on port: {server.server_port}")
    else:
        address = f"http://127.0.0.1:{server.server_port}/"
        print("Assignment Similarity Detector is ready.")
        print(f"Open this address in your browser: {address}")
        print("Press Ctrl+C here to stop the app.")
        Timer(0.7, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAssignment Similarity Detector stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
