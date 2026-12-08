# Information retrieval assignment: experimental report

## Dataset and implementation

The Streamlit app indexes 50 bundled excerpts: 10 each in TXT, PDF, DOCX,
XLSX, and CSV. The excerpts come from four public-domain-in-the-US Project
Gutenberg works; source links and setup instructions are in [README.md](./README.md).
The app also accepts an uploaded document collection.

The frontend displays extracted text, preprocessing, an inverted index, BM25
and Boolean search, biword and positional phrase indexes, dictionary benchmarks,
wildcard and spelling correction results, and inferences. The baseline uses
lowercasing, stop-word removal, and hyphen splitting; it uses no morphological
normalization. A local run indexed 2,378 terms and 5,516 tokens.

## Preprocessing experiment

Five queries were evaluated with Boolean OR across all 50 documents. For four
source-title queries, all excerpts from the named work were labeled relevant
using their source-work file names. For `author`, the two excerpts mentioning
the noun `author` or `authors` were judged relevant; `authority` was not.
All other documents were treated as non-relevant. Macro F1 is the mean of the
individual query F1 scores.

| Normalization | Stop words | Macro precision | Macro recall | Macro F1 |
|---|---|---:|---:|---:|
| None | Retained | 1.000 | 0.545 | 0.632 |
| Porter stemming | Retained | 0.933 | 0.645 | 0.658 |
| Rule-based lemmatization | Retained | 1.000 | 0.645 | 0.698 |
| None | Removed | 1.000 | 0.545 | 0.632 |
| Porter stemming | Removed | 0.933 | 0.645 | 0.658 |
| Rule-based lemmatization | Removed | 1.000 | 0.645 | 0.698 |

On this small set, lemmatization performed best. For `author`, exact matching
retrieved one of two relevant documents, stemming retrieved both plus an
irrelevant `authority` document, and lemmatization retrieved both without that
false positive. Stop-word removal did not change these query results. The
source-title queries do not comprehensively test inflections or semantic
relevance; more independently judged queries are needed for a general conclusion.
The app permits users to enter their own query/document judgments.

## Phrase queries

In a controlled two-document test, the query `new york city` produced two
biword candidates and one exact positional match. The false positive contained
the adjacent pairs separately, not the complete consecutive phrase. Positional
postings verify offsets and therefore reject that candidate. The app also shows
the comparison for the user's current collection and query.

## Dictionary experiment

The following local run used 300 repetitions per query, a randomly seeded
insertion order, and a B-tree minimum degree of 4. Search measures key lookup;
retrieval measures copying the posting IDs, not fetching full document contents.
Times are microseconds and vary with the machine and load.

| Query | BST search | BST retrieval | B-tree search | B-tree retrieval |
|---|---:|---:|---:|---:|
| frankenstein | 0.637 | 0.087 | 0.428 | 0.083 |
| alice | 0.302 | 0.087 | 0.349 | 0.085 |
| holmes | 0.676 | 0.085 | 0.416 | 0.086 |
| unknownterm | 0.438 | 0.074 | 0.398 | 0.098 |
| Mean | 0.513 | 0.083 | 0.398 | 0.088 |

The B-tree had lower mean search time in this run; BST posting-list copying
was slightly faster. These microbenchmarks do not establish a universal winner.

## Tolerant retrieval

On the bundled collection, `franken*` matched `frankenstein`, and the misspelled
`frankenstien` produced `frankenstein` at edit distance 2. Both terms map to two
documents. The app displays matching documents, uses a 2-gram index to filter
wildcard candidates, and verifies the complete pattern. Suggestions are limited
to the five nearest indexed terms within two edits.

## Limitations and improvements

The lemmatizer is rule-based and English-specific, scanned PDFs need OCR, and
retrieval is lexical rather than semantic. The sample judgments are few and
task-specific. Larger independently judged query sets, semantic ranking, OCR,
and benchmarks on larger collections would improve the evaluation.

## Virtual lab evidence

The measurements above were taken locally, not in the BITS virtual lab.
Repeat the experiments in the lab and add the required lab-specific
implementation description and demo evidence before submission.
