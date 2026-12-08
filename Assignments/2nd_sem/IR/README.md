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
  two edits away.
- **Evaluation and inference:** stemming and lemmatization are compared by macro
  precision, recall, and F1 using exact-token document matches as automatic relevance
  labels. This reproducible lexical proxy is not a substitute for human relevance
  judgments, and morphological matching can improve recall while lowering precision.

The rule-based lemmatizer is deliberately lightweight and may not recognize every
English inflection. The app does not download language models or NLP data at runtime.
Tree timings are machine-dependent microbenchmarks, and the index is in memory.

