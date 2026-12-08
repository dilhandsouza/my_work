"""Core document parsing and information-retrieval algorithms for the IR demo."""

from __future__ import annotations

import csv
import io
import math
import random
import re
import time
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable, Sequence

from docx import Document as WordDocument
from openpyxl import load_workbook
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from docx.opc.exceptions import PackageNotFoundError
from openpyxl.utils.exceptions import InvalidFileException


MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_ARCHIVE_FILES = 200
SUPPORTED_EXTENSIONS = {".txt", ".md", ".csv", ".pdf", ".docx", ".xlsx", ".html", ".htm"}

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "could", "did", "do", "does", "for", "from", "had", "has", "have",
    "he", "her", "hers", "him", "his", "i", "if", "in", "into", "is", "it",
    "its", "ll", "m", "may", "might", "more", "most", "must", "no", "not", "of", "on",
    "or", "our", "ours", "she", "should", "so", "such", "than", "that", "the",
    "their", "theirs", "them", "then", "there", "these", "they", "this", "those",
    "re", "s", "t", "to", "too", "up", "us", "ve", "was", "we", "were", "what", "when", "where",
    "which", "who", "whom", "will", "with", "would", "you", "your", "yours",
}

_IRREGULAR_LEMMAS = {
    "am": "be", "are": "be", "is": "be", "was": "be", "were": "be", "been": "be",
    "has": "have", "had": "have", "does": "do", "did": "do", "done": "do",
    "went": "go", "gone": "go", "children": "child", "men": "man", "women": "woman",
    "mice": "mouse", "geese": "goose", "feet": "foot", "teeth": "tooth",
    "better": "good", "best": "good", "worse": "bad", "worst": "bad",
}
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+(?:[-‐‑‒–—][A-Za-z0-9]+)*")


@dataclass(frozen=True)
class Document:
    name: str
    text: str
    file_type: str
    source: str = "upload"


@dataclass(frozen=True)
class ParseError:
    name: str
    message: str


def _read_text(data: bytes, name: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252")
        except UnicodeDecodeError as error:
            raise ValueError(f"{name} is not valid UTF-8 or Windows-1252 text.") from error


def _extract_document(name: str, data: bytes, source: str) -> Document:
    suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type {suffix or '(no extension)'}.")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"File is larger than the {MAX_FILE_BYTES // (1024 * 1024)} MB per-file limit.")

    if suffix in {".txt", ".md"}:
        text = _read_text(data, name)
    elif suffix in {".csv"}:
        rows = csv.reader(io.StringIO(_read_text(data, name)))
        text = "\n".join(" ".join(cell for cell in row if cell) for row in rows)
    elif suffix in {".html", ".htm"}:
        html_text = _read_text(data, name)
        text = re.sub(r"<[^>]*>", " ", html_text)
        text = re.sub(r"&(?:nbsp|amp|lt|gt|quot);", " ", text, flags=re.IGNORECASE)
    elif suffix == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(data), strict=False)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except (PdfReadError, ValueError) as error:
            raise ValueError(f"Could not read PDF: {error}") from error
    elif suffix == ".docx":
        try:
            word_doc = WordDocument(io.BytesIO(data))
        except (PackageNotFoundError, ValueError) as error:
            raise ValueError(f"Could not read Word document: {error}") from error
        parts = [paragraph.text for paragraph in word_doc.paragraphs]
        for table in word_doc.tables:
            parts.extend(" ".join(cell.text for cell in row.cells) for row in table.rows)
        text = "\n".join(parts)
    else:
        try:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except (InvalidFileException, ValueError, OSError) as error:
            raise ValueError(f"Could not read Excel workbook: {error}") from error
        parts = []
        try:
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    cells = [str(value) for value in row if value is not None]
                    if cells:
                        parts.append(" ".join(cells))
        finally:
            workbook.close()
        text = "\n".join(parts)

    if not text.strip():
        raise ValueError("No readable text was found (scanned PDFs need OCR before upload).")
    return Document(name=name, text=text, file_type=suffix.lstrip("."), source=source)


def parse_uploads(files: Iterable[tuple[str, bytes]]) -> tuple[list[Document], list[ParseError]]:
    """Parse uploaded files and safe ZIP members without extracting them to disk."""
    documents: list[Document] = []
    errors: list[ParseError] = []

    def add_file(name: str, data: bytes, source: str) -> None:
        try:
            documents.append(_extract_document(name, data, source))
        except ValueError as error:
            errors.append(ParseError(name=name, message=str(error)))

    for filename, payload in files:
        if len(payload) > MAX_ARCHIVE_BYTES:
            errors.append(ParseError(filename, "Upload exceeds the 100 MB total archive limit."))
            continue
        if filename.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    members = [item for item in archive.infolist() if not item.is_dir()]
                    if len(members) > MAX_ARCHIVE_FILES:
                        errors.append(ParseError(filename, f"ZIP contains more than {MAX_ARCHIVE_FILES} files."))
                        continue
                    total_size = sum(item.file_size for item in members)
                    if total_size > MAX_ARCHIVE_BYTES:
                        errors.append(ParseError(filename, "ZIP expands beyond the 100 MB total limit."))
                        continue
                    for member in members:
                        member_name = member.filename
                        if member_name.startswith("__MACOSX/") or member_name.rsplit("/", 1)[-1].startswith("."):
                            continue
                        add_file(member_name, archive.read(member), f"ZIP: {filename}")
            except (zipfile.BadZipFile, OSError, RuntimeError) as error:
                errors.append(ParseError(filename, f"Could not read ZIP archive: {error}"))
        else:
            add_file(filename, payload, "upload")

    return documents, errors


def tokenize(
    text: str,
    *,
    lowercase: bool = True,
    remove_stopwords: bool = False,
    split_hyphens: bool = True,
    normalizer: str = "None",
) -> list[str]:
    tokens = _TOKEN_PATTERN.findall(text)
    normalized: list[str] = []
    for token in tokens:
        pieces = re.split(r"[-‐‑‒–—]+", token) if split_hyphens else [token]
        for piece in pieces:
            if not piece:
                continue
            value = piece.lower() if lowercase or normalizer != "None" else piece
            if remove_stopwords and value.lower() in STOP_WORDS:
                continue
            if normalizer == "Porter stemming":
                value = porter_stem(value.lower())
            elif normalizer == "Rule-based lemmatization":
                value = lemmatize(value.lower())
            normalized.append(value)
    return normalized


def lemmatize(word: str) -> str:
    """Apply a small, corpus-free set of English inflection rules."""
    if word in _IRREGULAR_LEMMAS:
        return _IRREGULAR_LEMMAS[word]
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    if len(word) > 5 and word.endswith("ing"):
        stem = word[:-3]
        if len(stem) > 2 and stem[-1] == stem[-2]:
            return stem[:-1]
        if stem.endswith(("mak", "tak", "giv", "hav", "writ", "lov", "us")):
            return stem + "e"
        return stem
    if len(word) > 4 and word.endswith("ied"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("ed"):
        stem = word[:-2]
        if len(stem) > 2 and stem[-1] == stem[-2]:
            stem = stem[:-1]
        if stem.endswith(("at", "iz", "bl")):
            stem += "e"
        return stem
    return word


def porter_stem(word: str) -> str:
    """Apply the classic Porter suffix-reduction steps without external NLP data."""
    word = word.lower()
    if len(word) <= 2 or not word.isalpha():
        return word

    def consonant(index: int, value: str) -> bool:
        char = value[index]
        if char in "aeiou":
            return False
        if char == "y":
            return index == 0 or not consonant(index - 1, value)
        return True

    def measure(value: str) -> int:
        count = 0
        previous_vowel = False
        for index in range(len(value)):
            is_vowel = not consonant(index, value)
            if previous_vowel and not is_vowel:
                count += 1
            previous_vowel = is_vowel
        return count

    def has_vowel(value: str) -> bool:
        return any(not consonant(index, value) for index in range(len(value)))

    def ends_double_consonant(value: str) -> bool:
        return len(value) > 1 and value[-1] == value[-2] and consonant(len(value) - 1, value)

    def ends_cvc(value: str) -> bool:
        if len(value) < 3:
            return False
        return (
            consonant(len(value) - 1, value)
            and not consonant(len(value) - 2, value)
            and consonant(len(value) - 3, value)
            and value[-1] not in "wxy"
        )

    if word.endswith("sses"):
        word = word[:-2]
    elif word.endswith("ies"):
        word = word[:-2]
    elif word.endswith("ss"):
        pass
    elif word.endswith("s"):
        word = word[:-1]

    step1b_changed = False
    if word.endswith("eed"):
        stem = word[:-3]
        if measure(stem) > 0:
            word = stem + "ee"
    elif word.endswith("ed") and has_vowel(word[:-2]):
        word = word[:-2]
        step1b_changed = True
    elif word.endswith("ing") and has_vowel(word[:-3]):
        word = word[:-3]
        step1b_changed = True

    if step1b_changed:
        if word.endswith(("at", "bl", "iz")):
            word += "e"
        elif ends_double_consonant(word) and word[-1] not in "lsz":
            word = word[:-1]
        elif measure(word) == 1 and ends_cvc(word):
            word += "e"

    if word.endswith("y") and has_vowel(word[:-1]):
        word = word[:-1] + "i"

    step2 = {
        "ational": "ate", "tional": "tion", "enci": "ence", "anci": "ance",
        "izer": "ize", "abli": "able", "alli": "al", "entli": "ent",
        "eli": "e", "ousli": "ous", "ization": "ize", "ation": "ate",
        "ator": "ate", "alism": "al", "iveness": "ive", "fulness": "ful",
        "ousness": "ous", "aliti": "al", "iviti": "ive", "biliti": "ble",
        "logi": "log",
    }
    for suffix in sorted(step2, key=len, reverse=True):
        if word.endswith(suffix):
            stem = word[: -len(suffix)]
            if measure(stem) > 0:
                word = stem + step2[suffix]
            break

    step3 = {
        "icate": "ic", "ative": "", "alize": "al", "iciti": "ic",
        "ical": "ic", "ful": "", "ness": "",
    }
    for suffix in sorted(step3, key=len, reverse=True):
        if word.endswith(suffix):
            stem = word[: -len(suffix)]
            if measure(stem) > 0:
                word = stem + step3[suffix]
            break

    step4 = (
        "al", "ance", "ence", "er", "ic", "able", "ible", "ant", "ement",
        "ment", "ent", "ou", "ism", "ate", "iti", "ous", "ive", "ize",
    )
    for suffix in sorted(step4, key=len, reverse=True):
        if word.endswith(suffix):
            stem = word[: -len(suffix)]
            if measure(stem) > 1:
                word = stem
            break
    else:
        if word.endswith("ion"):
            stem = word[:-3]
            if measure(stem) > 1 and stem.endswith(("s", "t")):
                word = stem

    if word.endswith("e"):
        stem = word[:-1]
        stem_measure = measure(stem)
        if stem_measure > 1 or (stem_measure == 1 and not ends_cvc(stem)):
            word = stem
    if word.endswith("ll") and measure(word) > 1:
        word = word[:-1]
    return word


class SearchEngine:
    def __init__(
        self,
        documents: Sequence[Document],
        *,
        lowercase: bool = True,
        remove_stopwords: bool = True,
        split_hyphens: bool = True,
        normalizer: str = "None",
    ) -> None:
        self.documents = list(documents)
        self.lowercase = lowercase
        self.remove_stopwords = remove_stopwords
        self.split_hyphens = split_hyphens
        self.normalizer = normalizer
        self.document_by_id = {index: document for index, document in enumerate(self.documents)}
        self.tokens_by_id: dict[int, list[str]] = {}
        self.inverted: dict[str, dict[int, int]] = defaultdict(dict)
        self.positions: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
        self.biwords: dict[tuple[str, str], set[int]] = defaultdict(set)

        for doc_id, document in self.document_by_id.items():
            tokens = tokenize(
                document.text,
                lowercase=lowercase,
                remove_stopwords=remove_stopwords,
                split_hyphens=split_hyphens,
                normalizer=normalizer,
            )
            self.tokens_by_id[doc_id] = tokens
            for term, frequency in Counter(tokens).items():
                self.inverted[term][doc_id] = frequency

            phrase_tokens = tokenize(
                document.text,
                lowercase=lowercase,
                remove_stopwords=False,
                split_hyphens=split_hyphens,
                normalizer=normalizer,
            )
            for position, term in enumerate(phrase_tokens):
                self.positions[term][doc_id].append(position)
            for left, right in zip(phrase_tokens, phrase_tokens[1:]):
                self.biwords[(left, right)].add(doc_id)

    @property
    def vocabulary(self) -> set[str]:
        return set(self.inverted)

    def search(self, query: str, method: str = "BM25", limit: int = 20) -> list[tuple[int, float, list[str]]]:
        terms = tokenize(
            query,
            lowercase=self.lowercase,
            remove_stopwords=self.remove_stopwords,
            split_hyphens=self.split_hyphens,
            normalizer=self.normalizer,
        )
        if not terms:
            return []
        unique_terms = list(dict.fromkeys(terms))
        postings = [self.inverted.get(term, {}) for term in unique_terms]
        if method == "Boolean AND":
            candidate_ids = set(postings[0]) if postings else set()
            for posting in postings[1:]:
                candidate_ids.intersection_update(posting)
        elif method == "Boolean OR":
            candidate_ids = set().union(*(set(posting) for posting in postings))
        else:
            candidate_ids = set().union(*(set(posting) for posting in postings))

        scored: list[tuple[int, float, list[str]]] = []
        document_count = max(1, len(self.documents))
        average_length = (
            sum(len(tokens) for tokens in self.tokens_by_id.values()) / document_count
        )
        for doc_id in candidate_ids:
            matched = [term for term, posting in zip(unique_terms, postings) if doc_id in posting]
            if method == "BM25":
                document_length = len(self.tokens_by_id[doc_id])
                score = 0.0
                for term, posting in zip(unique_terms, postings):
                    frequency = posting.get(doc_id, 0)
                    if not frequency:
                        continue
                    document_frequency = len(posting)
                    inverse_document_frequency = math.log(
                        1 + (document_count - document_frequency + 0.5) / (document_frequency + 0.5)
                    )
                    denominator = frequency + 1.2 * (
                        1 - 0.75 + 0.75 * document_length / max(average_length, 1)
                    )
                    score += inverse_document_frequency * frequency * 2.2 / denominator
            else:
                score = float(len(matched))
            scored.append((doc_id, score, matched))
        scored.sort(key=lambda hit: (-hit[1], self.document_by_id[hit[0]].name.casefold()))
        return scored[:limit]

    def phrase_search(self, query: str, method: str = "Positional index") -> set[int]:
        terms = tokenize(
            query,
            lowercase=self.lowercase,
            remove_stopwords=False,
            split_hyphens=self.split_hyphens,
            normalizer=self.normalizer,
        )
        if not terms:
            return set()
        pairs = list(zip(terms, terms[1:]))
        if method == "Biword index":
            if not pairs:
                return set(self.positions.get(terms[0], {}))
            candidate_docs = set(self.biwords.get(pairs[0], set()))
            for pair in pairs[1:]:
                candidate_docs.intersection_update(self.biwords.get(pair, set()))
            return candidate_docs

        candidate_docs = set(self.positions.get(terms[0], {}))
        for term in terms[1:]:
            candidate_docs.intersection_update(self.positions.get(term, {}))
        matches: set[int] = set()
        for doc_id in candidate_docs:
            starts = set(self.positions[terms[0]][doc_id])
            for offset, term in enumerate(terms[1:], start=1):
                term_positions = set(self.positions[term][doc_id])
                starts.intersection_update(position - offset for position in term_positions)
                if not starts:
                    break
            if starts:
                matches.add(doc_id)
        return matches

    def index_rows(self, limit: int | None = None) -> list[dict[str, object]]:
        rows = []
        for term in sorted(self.inverted):
            postings = self.inverted[term]
            rows.append(
                {
                    "term": term,
                    "document frequency": len(postings),
                    "postings (document: frequency)": ", ".join(
                        f"{self.document_by_id[doc_id].name}: {frequency}"
                        for doc_id, frequency in sorted(postings.items())
                    ),
                }
            )
            if limit is not None and len(rows) >= limit:
                break
        return rows

    def top_terms(self, count: int = 8) -> list[str]:
        ranked = sorted(
            self.inverted.items(),
            key=lambda item: (-len(item[1]), item[0]),
        )
        return [term for term, _ in ranked[:count]]


def compare_normalizers(
    documents: Sequence[Document],
    judgments: Sequence[tuple[str, set[int]]],
    *,
    lowercase: bool = True,
    split_hyphens: bool = True,
) -> tuple[list[dict[str, float | int | str | bool]], list[dict[str, float | int | str | bool]]]:
    """Evaluate Boolean OR retrieval against independently supplied relevance judgments."""
    if not judgments:
        raise ValueError("Provide at least one judged query.")
    valid_ids = set(range(len(documents)))
    for query, relevant in judgments:
        if not query.strip() or not relevant or not relevant <= valid_ids:
            raise ValueError("Each query needs at least one valid relevant document.")

    summaries: list[dict[str, float | int | str | bool]] = []
    details: list[dict[str, float | int | str | bool]] = []
    for remove_stopwords in (False, True):
        for normalizer in ("None", "Porter stemming", "Rule-based lemmatization"):
            engine = SearchEngine(
                documents, lowercase=lowercase, remove_stopwords=remove_stopwords,
                split_hyphens=split_hyphens, normalizer=normalizer,
            )
            metrics: list[tuple[float, float, float]] = []
            for query, relevant in judgments:
                retrieved = {doc_id for doc_id, _, _ in engine.search(query, "Boolean OR", limit=len(documents))}
                overlap = len(relevant & retrieved)
                precision = overlap / len(retrieved) if retrieved else 0.0
                recall = overlap / len(relevant)
                f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
                metrics.append((precision, recall, f1))
                details.append({
                    "query": query, "normalizer": normalizer, "stop words removed": remove_stopwords,
                    "relevant": len(relevant), "retrieved": len(retrieved), "relevant retrieved": overlap,
                    "precision": precision, "recall": recall, "F1": f1,
                })
            summaries.append({
                "normalizer": normalizer, "stop words removed": remove_stopwords,
                "queries": len(metrics),
                "macro precision": sum(item[0] for item in metrics) / len(metrics),
                "macro recall": sum(item[1] for item in metrics) / len(metrics),
                "macro F1": sum(item[2] for item in metrics) / len(metrics),
            })
    return summaries, details


@dataclass
class _BSTNode:
    key: str
    value: list[int]
    left: _BSTNode | None = None
    right: _BSTNode | None = None


class BinarySearchTree:
    def __init__(self) -> None:
        self.root: _BSTNode | None = None

    def insert(self, key: str, value: list[int]) -> None:
        if self.root is None:
            self.root = _BSTNode(key, value)
            return
        node = self.root
        while True:
            if key == node.key:
                node.value = value
                return
            if key < node.key:
                if node.left is None:
                    node.left = _BSTNode(key, value)
                    return
                node = node.left
            else:
                if node.right is None:
                    node.right = _BSTNode(key, value)
                    return
                node = node.right

    def search(self, key: str) -> list[int] | None:
        node = self.root
        while node is not None:
            if key == node.key:
                return node.value
            node = node.left if key < node.key else node.right
        return None


@dataclass
class _BTreeNode:
    leaf: bool = True
    keys: list[str] | None = None
    values: list[list[int]] | None = None
    children: list[_BTreeNode] | None = None

    def __post_init__(self) -> None:
        self.keys = [] if self.keys is None else self.keys
        self.values = [] if self.values is None else self.values
        self.children = [] if self.children is None else self.children


class BTree:
    def __init__(self, minimum_degree: int = 4) -> None:
        self.minimum_degree = minimum_degree
        self.root = _BTreeNode()

    def search(self, key: str) -> list[int] | None:
        node = self.root
        while True:
            keys = node.keys or []
            index = bisect_left(keys, key)
            if index < len(keys) and keys[index] == key:
                return (node.values or [])[index]
            if node.leaf:
                return None
            node = (node.children or [])[index]

    def insert(self, key: str, value: list[int]) -> None:
        root = self.root
        if len(root.keys or []) == 2 * self.minimum_degree - 1:
            new_root = _BTreeNode(leaf=False, children=[root])
            self.root = new_root
            self._split_child(new_root, 0)
            self._insert_non_full(new_root, key, value)
        else:
            self._insert_non_full(root, key, value)

    def _split_child(self, parent: _BTreeNode, index: int) -> None:
        degree = self.minimum_degree
        full_child = (parent.children or [])[index]
        sibling = _BTreeNode(leaf=full_child.leaf)
        sibling.keys = (full_child.keys or [])[degree:]
        sibling.values = (full_child.values or [])[degree:]
        median_key = (full_child.keys or [])[degree - 1]
        median_value = (full_child.values or [])[degree - 1]
        full_child.keys = (full_child.keys or [])[: degree - 1]
        full_child.values = (full_child.values or [])[: degree - 1]
        if not full_child.leaf:
            sibling.children = (full_child.children or [])[degree:]
            full_child.children = (full_child.children or [])[:degree]
        if parent.children is None or parent.keys is None or parent.values is None:
            raise RuntimeError("B-tree node arrays were not initialized.")
        parent.children.insert(index + 1, sibling)
        parent.keys.insert(index, median_key)
        parent.values.insert(index, median_value)

    def _insert_non_full(self, node: _BTreeNode, key: str, value: list[int]) -> None:
        index = bisect_left(node.keys or [], key)
        if index < len(node.keys or []) and (node.keys or [])[index] == key:
            if node.values is None:
                raise RuntimeError("B-tree node arrays were not initialized.")
            node.values[index] = value
            return
        if node.leaf:
            if node.keys is None or node.values is None:
                raise RuntimeError("B-tree node arrays were not initialized.")
            node.keys.insert(index, key)
            node.values.insert(index, value)
            return
        child = (node.children or [])[index]
        if len(child.keys or []) == 2 * self.minimum_degree - 1:
            self._split_child(node, index)
            if key == (node.keys or [])[index]:
                if node.values is None:
                    raise RuntimeError("B-tree node arrays were not initialized.")
                node.values[index] = value
                return
            if key > (node.keys or [])[index]:
                index += 1
        self._insert_non_full((node.children or [])[index], key, value)


def benchmark_trees(
    inverted_index: dict[str, dict[int, int]],
    queries: Sequence[str],
    repetitions: int = 300,
) -> list[dict[str, float | int | str]]:
    """Measure lookup and posting-list materialization over repeated searches."""
    terms = list(inverted_index)
    insertion_order = terms.copy()
    random.Random(42).shuffle(insertion_order)
    trees: dict[str, BinarySearchTree | BTree] = {
        "Binary search tree": BinarySearchTree(),
        "B-tree (minimum degree 4)": BTree(minimum_degree=4),
    }
    postings = {term: sorted(indexed) for term, indexed in inverted_index.items()}
    for tree in trees.values():
        for term in insertion_order:
            tree.insert(term, postings[term])

    rows: list[dict[str, float | int | str]] = []
    for query in queries:
        key = query.strip()
        if not key:
            continue
        for name, tree in trees.items():
            search_ns = 0
            retrieval_ns = 0
            count = 0
            for _ in range(repetitions):
                start = time.perf_counter_ns()
                found = tree.search(key)
                search_ns += time.perf_counter_ns() - start
                start = time.perf_counter_ns()
                retrieved = list(found or ())
                retrieval_ns += time.perf_counter_ns() - start
                count = len(retrieved)
            rows.append(
                {
                    "query": key,
                    "tree": name,
                    "documents found": count,
                    "mean query search (µs)": search_ns / repetitions / 1000,
                    "mean postings retrieval (µs)": retrieval_ns / repetitions / 1000,
                }
            )
    return rows


def _make_kgram_index(vocabulary: Iterable[str], k: int = 2) -> dict[str, set[str]]:
    index: dict[str, set[str]] = defaultdict(set)
    for term in vocabulary:
        padded = "$" + term + "$"
        for offset in range(len(padded) - k + 1):
            index[padded[offset : offset + k]].add(term)
    return index


def wildcard_search(
    vocabulary: Iterable[str], pattern: str, limit: int = 50, *, case_sensitive: bool = False,
) -> tuple[list[str], int]:
    """Use a 2-gram candidate index then exact wildcard verification."""
    original_terms = set(vocabulary)
    normalized_terms: dict[str, set[str]] = defaultdict(set)
    for term in original_terms:
        normalized_terms[term if case_sensitive else term.lower()].add(term)
    terms = set(normalized_terms)
    pattern = pattern if case_sensitive else pattern.lower()
    kgram_index = _make_kgram_index(terms)
    literal_runs = [part for part in re.split(r"[*?]+", pattern) if part]
    grams = {
        part[index : index + 2]
        for part in literal_runs
        for index in range(len(part) - 1)
    }
    candidates = terms
    if grams:
        for gram in grams:
            candidates = candidates.intersection(kgram_index.get(gram, set()))
    regex = re.compile(
        "".join(".*" if char == "*" else "." if char == "?" else re.escape(char) for char in pattern)
    )
    matches = sorted(
        original for term in candidates if regex.fullmatch(term) for original in normalized_terms[term]
    )
    return matches[:limit], sum(len(normalized_terms[term]) for term in candidates)


def edit_distance(left: str, right: str) -> int:
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for row, left_char in enumerate(left, start=1):
        current = [row]
        for column, right_char in enumerate(right, start=1):
            current.append(
                min(
                    current[column - 1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


def spelling_suggestions(
    vocabulary: Iterable[str],
    query: str,
    document_frequencies: dict[str, int],
    limit: int = 5,
    maximum_distance: int = 2,
    *,
    case_sensitive: bool = False,
) -> list[tuple[str, int]]:
    candidates = []
    for term in vocabulary:
        distance = edit_distance(
            query if case_sensitive else query.lower(),
            term if case_sensitive else term.lower(),
        )
        if distance <= maximum_distance:
            candidates.append((term, distance))
    candidates.sort(key=lambda item: (item[1], -document_frequencies.get(item[0], 0), item[0]))
    return candidates[:limit]

