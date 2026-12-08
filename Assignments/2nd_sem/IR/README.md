# Information retrieval lab

This Streamlit application implements the workflow in
[`IR_Assignment1_2026-27_S1.docx`](./IR_Assignment1_2026-27_S1.docx): document upload,
preprocessing and inverted indexing, ranked and Boolean search, biword and positional
phrase search, BST/B-tree timing, tolerant retrieval, and an in-app inference section.

## Run locally

From this directory in Windows PowerShell:

Use Python 3.10 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The bundled `sample_documents.zip` is loaded automatically when no files are uploaded.
It contains **50 documents**: 10 each of TXT, PDF, DOCX, XLSX, and CSV. Upload the ZIP
or individual supported files (TXT, Markdown, CSV, PDF, DOCX, XLSX, or HTML) using the
sidebar to replace the demo collection. ZIP files are read in memory and are not
extracted to disk. Scanned PDFs require OCR before they can be searched.

The archive contains excerpts from four Project Gutenberg plain-text ebooks in
five formats. Project Gutenberg lists
these editions as public domain in the United States; confirm the applicable rights
for your own jurisdiction and follow Project Gutenberg's terms when redistributing.
This README records the source URLs; archive file names identify their respective work.

| Work | Project Gutenberg source |
|---|---|
| *Pride and Prejudice*, ebook 1342 | <https://www.gutenberg.org/cache/epub/1342/pg1342.txt> |
| *Frankenstein*, ebook 84 | <https://www.gutenberg.org/cache/epub/84/pg84.txt> |
| *Alice's Adventures in Wonderland*, ebook 11 | <https://www.gutenberg.org/cache/epub/11/pg11.txt> |
| *The Adventures of Sherlock Holmes*, ebook 1661 | <https://www.gutenberg.org/cache/epub/1661/pg1661.txt> |

## What is implemented

- **Preprocessing:** tokenization, lowercasing, optional English stop-word removal,
  optional splitting of hyphenated terms, Porter stemming, and corpus-free
  rule-based lemmatization. The UI shows before/after tokens and the term-to-document
  inverted index.
- **Search:** BM25 ranking, Boolean AND, and Boolean OR; query and document processing
  use the same selected settings.
- **Phrase queries:** document-level biword candidates and exact positional matching.
  The app displays both index representations and explains the current query's
  false positives, if any. An optional fixed example illustrates how separated
  biwords can create a false positive for a longer phrase.
- **Dictionary comparison:** a binary search tree and a B-tree (minimum degree 4)
  store term postings. Repeated query search and posting retrieval times are measured
  separately and displayed per query and as averages.
- **Tolerant retrieval:** a 2-gram index narrows wildcard candidates before full
  pattern verification; Levenshtein distance suggests spelling corrections up to
  two edits away. Both show the documents containing the matched or suggested terms.
- **Evaluation and inference:** the app compares no normalization, Porter stemming,
  and rule-based lemmatization with and without stop-word removal. It uses Boolean
  OR retrieval over the complete collection and reports macro precision, recall,
  and the mean of per-query F1 scores. Each query has independently specified
  relevant documents; unselected documents count as non-relevant.

The sample comparison uses four source-title queries, with relevance determined by
the work named in each bundled file, and one manually reviewed `author` query
judged relevant for the noun `author` or `authors`, but not `authority`. These five
queries are a small, task-specific demonstration, not a general semantic benchmark.
For your own collection, open **Inferences**, enter a query, select all relevant
documents after inspecting them, and choose **Add or update judgment**. Repeat for
multiple queries; the resulting comparison and per-query counts update automatically.
Review all documents for each query, since documents not selected are treated as
non-relevant. Judgments are stored only in the current Streamlit session and are
cleared when the collection changes.

Case-sensitive search is available when lowercasing is disabled and normalization is
set to **None**. The stemmer and lemmatizer lowercase their inputs as part of their
normalization. A sample experimental report is available in [REPORT.md](./REPORT.md).

The rule-based lemmatizer is deliberately lightweight and may not recognize every
English inflection. The app does not download language models or NLP data at runtime.
Tree timings are machine-dependent microbenchmarks, and the index is in memory.

