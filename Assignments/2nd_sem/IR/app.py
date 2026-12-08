from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path

import streamlit as st

from ir_engine import (
    Document,
    SearchEngine,
    benchmark_trees,
    compare_normalizers,
    parse_uploads,
    spelling_suggestions,
    tokenize,
    wildcard_search,
)


APP_DIR = Path(__file__).resolve().parent
SAMPLE_ARCHIVE = APP_DIR / "sample_documents.zip"
UPLOAD_TYPES = ["csv", "docx", "html", "htm", "md", "pdf", "txt", "xlsx", "zip"]


def render_table(rows: list[dict[str, object]], description: str) -> None:
    st.caption(description)
    if not rows:
        st.info("No rows to display.")
        return
    columns = list(rows[0])

    def cell(value: object) -> str:
        text = html.escape(str(value), quote=False).replace("\r", " ").replace("\n", " ")
        return re.sub(r"([\\`*_{}\[\]()#+.!|>-])", r"\\\1", text)

    lines = [
        "| " + " | ".join(cell(column) for column in columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    lines.extend(
        "| " + " | ".join(cell(row.get(column, "")) for column in columns) + " |"
        for row in rows
    )
    st.markdown("\n".join(lines))


def render_term_documents(engine: SearchEngine, terms: list[str], description: str) -> None:
    matched: dict[int, list[str]] = {}
    for term in terms:
        for doc_id in engine.inverted.get(term, {}):
            matched.setdefault(doc_id, []).append(term)
    rows = [
        {"document": engine.document_by_id[doc_id].name, "matched terms": ", ".join(sorted(matched[doc_id]))}
        for doc_id in sorted(matched)
    ]
    render_table(rows, description)


st.set_page_config(
    page_title="Information retrieval lab",
    page_icon=":material/search:",
    layout="wide",
)

st.title("Information retrieval lab")
st.caption(
    "An end-to-end IR workbench: upload a collection, inspect preprocessing, "
    "search, compare indexes, and test imperfect queries."
)

with st.sidebar:
    st.header("Collection and preprocessing")
    uploaded_files = st.file_uploader(
        "Upload documents or one ZIP collection",
        type=UPLOAD_TYPES,
        accept_multiple_files=True,
        help="Supports TXT, Markdown, CSV, PDF, DOCX, XLSX, HTML, and ZIP files.",
        key="collection_upload",
    )
    lowercase = st.checkbox("Lowercase text", value=True, key="lowercase")
    remove_stopwords = st.checkbox("Remove English stop words", value=True, key="remove_stopwords")
    split_hyphens = st.checkbox("Split hyphenated words", value=True, key="split_hyphens")
    normalizer = st.selectbox(
        "Morphological normalization",
        ["None", "Porter stemming", "Rule-based lemmatization"],
        help="The lemmatizer uses local English inflection rules and does not download language data.",
        key="normalizer",
    )
    if not lowercase and normalizer != "None":
        st.caption("Stemming and lemmatization lowercase terms as part of normalization.")
    retrieval_method = st.selectbox(
        "Retrieval method",
        ["BM25", "Boolean AND", "Boolean OR"],
        help="BM25 ranks documents; Boolean modes return documents matching all or any query terms.",
        key="retrieval_method",
    )

if uploaded_files:
    upload_payloads = [(uploaded.name, uploaded.getvalue()) for uploaded in uploaded_files]
    signature_hash = hashlib.sha256()
    for name, data in upload_payloads:
        encoded_name = name.encode("utf-8")
        signature_hash.update(len(encoded_name).to_bytes(4, "big"))
        signature_hash.update(encoded_name)
        signature_hash.update(len(data).to_bytes(8, "big"))
        signature_hash.update(data)
    upload_signature = signature_hash.hexdigest()
    if st.session_state.get("upload_signature") != upload_signature:
        parsed_documents, parse_errors = parse_uploads(upload_payloads)
        st.session_state["upload_signature"] = upload_signature
        st.session_state["uploaded_documents"] = parsed_documents
        st.session_state["upload_errors"] = parse_errors
    documents = st.session_state.get("uploaded_documents", [])
    parse_errors = st.session_state.get("upload_errors", [])
    collection_name = "Uploaded collection"
else:
    if "sample_documents" not in st.session_state:
        if SAMPLE_ARCHIVE.exists():
            sample_documents, sample_errors = parse_uploads(
                [(SAMPLE_ARCHIVE.name, SAMPLE_ARCHIVE.read_bytes())]
            )
        else:
            sample_documents = []
            sample_errors = []
        st.session_state["sample_documents"] = sample_documents
        st.session_state["sample_errors"] = sample_errors
    documents = st.session_state["sample_documents"]
    parse_errors = st.session_state["sample_errors"]
    collection_name = "Included Project Gutenberg sample collection"

if parse_errors:
    with st.expander(f"Files that could not be read ({len(parse_errors)})", expanded=True):
        for error in parse_errors:
            st.error(f"{error.name}: {error.message}")

if not documents:
    if not uploaded_files:
        st.error(
            "The bundled sample archive is missing or unreadable. Restore "
            "`sample_documents.zip` or upload a document collection."
        )
    else:
        st.error("No supported documents were readable. Correct the file errors above and upload again.")
    st.stop()

engine = SearchEngine(
    documents,
    lowercase=lowercase,
    remove_stopwords=remove_stopwords,
    split_hyphens=split_hyphens,
    normalizer=normalizer,
)
benchmark_context = (
    collection_name,
    st.session_state.get("upload_signature") if uploaded_files else "sample",
    lowercase,
    remove_stopwords,
    split_hyphens,
    normalizer,
)
if st.session_state.get("benchmark_context") != benchmark_context:
    st.session_state["benchmark_context"] = benchmark_context
    st.session_state["benchmark_rows"] = None
    st.session_state["benchmark_averages"] = None

top_metrics = st.columns(4)
top_metrics[0].metric("Documents", f"{len(documents):,}")
top_metrics[1].metric("Indexed terms", f"{len(engine.vocabulary):,}")
top_metrics[2].metric("Indexed tokens", f"{sum(map(len, engine.tokens_by_id.values())):,}")
top_metrics[3].metric("Collection", collection_name)

if not uploaded_files:
    st.info(
        "The 50-file demo collection is loaded automatically. Upload your own files above to replace it; "
        "the app reads ZIP contents in memory and does not extract them to disk."
    )

tabs = st.tabs(
    [
        "Collection and preprocessing",
        "Search",
        "Phrase queries",
        "Dictionary trees",
        "Tolerant retrieval",
        "Inferences",
    ]
)

with tabs[0]:
    st.header("Collection and preprocessing")
    st.caption(
        "Tokenization is performed in the app. Lowercasing, stop-word removal, hyphen handling, "
        "and stemming or lemmatization can be changed in the sidebar."
    )

    document_rows = [
        {
            "document": document.name,
            "format": document.file_type.upper(),
            "characters": len(document.text),
            "source": document.source,
            "preview": re.sub(r"\s+", " ", document.text)[:180],
        }
        for document in documents
    ]
    render_table(
        document_rows,
        f"Uploaded collection with {len(documents)} documents, formats, character counts, sources, and previews.",
    )

    selected_name = st.selectbox(
        "Choose a document to inspect",
        [document.name for document in documents],
        key="selected_document",
    )
    selected_document = next(document for document in documents if document.name == selected_name)
    with st.expander("View complete extracted document text"):
        st.text(selected_document.text)

    st.subheader("Preprocessing steps")
    raw_tokens = tokenize(
        selected_document.text,
        lowercase=False,
        remove_stopwords=False,
        split_hyphens=False,
    )
    processed_tokens = tokenize(
        selected_document.text,
        lowercase=lowercase,
        remove_stopwords=remove_stopwords,
        split_hyphens=split_hyphens,
        normalizer=normalizer,
    )
    before_column, after_column = st.columns(2)
    with before_column:
        st.markdown("**Tokenized input**")
        st.code(" ".join(raw_tokens[:160]) or "(no tokens found)", language=None)
        st.caption(f"{len(raw_tokens):,} tokens before the selected transformations.")
    with after_column:
        st.markdown("**After selected transformations**")
        st.code(" ".join(processed_tokens[:160]) or "(no tokens remain)", language=None)
        st.caption(f"{len(processed_tokens):,} tokens after the selected transformations.")

    st.subheader("Inverted index")
    st.caption(
        f"Term → document frequency and term frequency by document. "
        f"Showing the first 100 of {len(engine.vocabulary):,} terms in alphabetical order."
    )
    render_table(
        engine.index_rows(limit=100),
        f"Inverted index: term, document frequency, and per-document term frequency. "
        f"First 100 of {len(engine.vocabulary):,} terms.",
    )

with tabs[1]:
    st.header("Search the collection")
    st.caption(
        "The selected preprocessing options apply consistently to both documents and queries. "
        "Use quotes only in the phrase-query section."
    )
    with st.form("search_form"):
        query = st.text_input(
            "Search query",
            placeholder="For example: creature, science, or London",
            key="search_query",
            max_chars=200,
        )
        result_limit = st.slider("Maximum results", min_value=1, max_value=30, value=10)
        submitted = st.form_submit_button(
            "Run search",
            icon=":material/search:",
            key="search_submit",
        )
    if submitted:
        results = engine.search(query, retrieval_method, limit=result_limit)
        if not query.strip():
            st.warning("Enter one or more search terms.")
        elif not results:
            st.info("No documents matched this query with the selected preprocessing options.")
        else:
            st.success(f"Found {len(results)} matching document(s) using {retrieval_method}.")
            result_rows = []
            for doc_id, score, matched_terms in results:
                document = engine.document_by_id[doc_id]
                result_rows.append(
                    {
                        "rank": len(result_rows) + 1,
                        "document": document.name,
                        "score": round(score, 5),
                        "matched terms": ", ".join(matched_terms),
                        "snippet": re.sub(r"\s+", " ", document.text)[:240],
                    }
                )
            render_table(
                result_rows,
                f"Ranked document results for the query: {query}",
            )
    if retrieval_method == "BM25":
        st.caption(
            "BM25 uses term frequency, inverse document frequency, and document-length normalization "
            "(k1 = 1.2, b = 0.75)."
        )
    elif retrieval_method == "Boolean AND":
        st.caption("Boolean AND returns documents containing every distinct query term.")
    else:
        st.caption("Boolean OR returns documents containing at least one distinct query term.")

with tabs[2]:
    st.header("Phrase query comparison")
    st.caption(
        "Phrase indexes keep stop words and original token positions so phrase matching checks true adjacency."
    )
    phrase_query = st.text_input(
        "Phrase query",
        value="new york city",
        placeholder="For example: new york city",
        key="phrase_query",
        max_chars=120,
    )
    biword_matches = engine.phrase_search(phrase_query, "Biword index")
    positional_matches = engine.phrase_search(phrase_query, "Positional index")
    biword_column, positional_column = st.columns(2)
    with biword_column:
        st.subheader("Biword index result")
        st.write(f"{len(biword_matches)} candidate document(s)")
        st.text(
            "\n".join(engine.document_by_id[doc_id].name for doc_id in sorted(biword_matches))
            or "No matches"
        )
    with positional_column:
        st.subheader("Positional index result")
        st.write(f"{len(positional_matches)} exact phrase match(es)")
        st.text(
            "\n".join(engine.document_by_id[doc_id].name for doc_id in sorted(positional_matches))
            or "No matches"
        )

    terms = tokenize(
        phrase_query,
        lowercase=lowercase,
        remove_stopwords=False,
        split_hyphens=split_hyphens,
        normalizer=normalizer,
    )
    st.subheader("Index representations")
    if terms:
        query_pairs = list(zip(terms, terms[1:]))
        biword_rows = [
            {
                "biword": f"{left} {right}",
                "document postings": ", ".join(
                    engine.document_by_id[doc_id].name
                    for doc_id in sorted(engine.biwords.get((left, right), set()))
                )
                or "—",
            }
            for left, right in query_pairs
        ]
        position_rows = [
            {
                "term": term,
                "document": engine.document_by_id[doc_id].name,
                "positions": ", ".join(map(str, positions)),
            }
            for term in dict.fromkeys(terms)
            for doc_id, positions in engine.positions.get(term, {}).items()
        ][:100]
        representation_left, representation_right = st.columns(2)
        with representation_left:
            st.markdown("**Query biwords and postings**")
            render_table(
                biword_rows,
                "Adjacent word pairs from the phrase query and documents containing each pair.",
            )
        with representation_right:
            st.markdown("**Positional postings**")
            render_table(
                position_rows,
                "Phrase query terms with document names and token positions; showing up to 100 postings.",
            )

    st.subheader("Why biword matching can produce false positives")
    if not terms:
        st.info("Enter a phrase containing at least one searchable word to compare its results.")
    else:
        st.text(f"Processed query: {' '.join(terms)}")
        if len(terms) == 1:
            st.write(
                "A single-word query has no biwords. Both methods use the word's positional postings, "
                "so biword false positives do not apply."
            )
        else:
            st.text("Query biwords: " + "; ".join(f"{left} {right}" for left, right in query_pairs))
            false_positives = biword_matches - positional_matches
            if false_positives:
                st.write(
                    f"{len(false_positives)} candidate document(s) contain every query biword, "
                    "but not the full processed phrase at consecutive token positions. "
                    "The pairs occur separately or do not overlap in the required order:"
                )
                st.text("\n".join(engine.document_by_id[doc_id].name for doc_id in sorted(false_positives)))
            elif not biword_matches:
                st.write(
                    "No document contains every query biword, so there are no candidates to verify "
                    "and no observed false positives for this query."
                )
            elif len(terms) == 2:
                st.write(
                    "This query has one biword. Each candidate contains that adjacent pair, "
                    "so the biword and positional results agree."
                )
            else:
                st.write(
                    f"All {len(biword_matches)} biword candidate(s) also contain the full processed "
                    "phrase at consecutive token positions. There are no observed false positives "
                    "for this query, though separate pairs can cause them for longer phrases."
                )
        st.caption(
            "Phrase matching uses the selected case, hyphen, and normalization settings and retains stop words."
        )

    with st.expander("Optional fixed example of a biword false positive"):
        demonstration = Document(
            name="Controlled biword false-positive example",
            text="New York is historic; York City is nearby.",
            file_type="example",
            source="in-app demonstration",
        )
        demo_engine = SearchEngine(
            [demonstration],
            lowercase=True,
            remove_stopwords=False,
            split_hyphens=True,
        )
        demo_biword = demo_engine.phrase_search("new york city", "Biword index")
        demo_positional = demo_engine.phrase_search("new york city", "Positional index")
        st.write(
            "For the fixed query “new york city”, the text contains “new york” and “york city” "
            "as separate pairs, but not the contiguous phrase. A document-level biword intersection "
            "accepts it; positional matching rejects it."
        )
        st.code(demonstration.text, language=None)
        st.write(
            f"Fixed example — biword candidate: {'yes' if demo_biword else 'no'}; "
            f"exact positional match: {'yes' if demo_positional else 'no'}."
        )

with tabs[3]:
    st.header("BST and B-tree dictionary benchmark")
    st.caption(
        "Both structures store the same term-to-postings dictionary. Search time measures key lookup; "
        "retrieval time measures materializing the matching document IDs. Index construction is excluded."
    )
    default_queries = ", ".join(engine.top_terms(5))
    with st.form("tree_benchmark_form"):
        benchmark_query_text = st.text_input(
            "Comma-separated dictionary queries",
            value=default_queries,
            help="Use several terms, including a term that is absent if you want to test misses.",
            key="tree_queries",
            max_chars=1000,
        )
        benchmark_submitted = st.form_submit_button(
            "Run tree benchmark",
            icon=":material/speed:",
            key="tree_submit",
        )
    if benchmark_submitted:
        benchmark_queries = [
            term.strip()
            for term in benchmark_query_text.split(",")
            if term.strip()
        ][:20]
        benchmark_queries = [
            token
            for query_term in benchmark_queries
            for token in tokenize(
                query_term,
                lowercase=lowercase,
                remove_stopwords=False,
                split_hyphens=split_hyphens,
                normalizer=normalizer,
            )
        ]
        if not benchmark_queries:
            st.warning("Enter at least one dictionary term.")
            st.session_state["benchmark_rows"] = None
            st.session_state["benchmark_averages"] = None
        else:
            benchmark_rows = benchmark_trees(engine.inverted, benchmark_queries)
            averages = []
            for tree_name in dict.fromkeys(str(row["tree"]) for row in benchmark_rows):
                tree_rows = [row for row in benchmark_rows if row["tree"] == tree_name]
                averages.append(
                    {
                        "tree": tree_name,
                        "mean query search (µs)": round(
                            sum(float(row["mean query search (µs)"]) for row in tree_rows)
                            / len(tree_rows),
                            3,
                        ),
                        "mean postings retrieval (µs)": round(
                            sum(float(row["mean postings retrieval (µs)"]) for row in tree_rows)
                            / len(tree_rows),
                            3,
                        ),
                    }
                )
            st.session_state["benchmark_rows"] = benchmark_rows
            st.session_state["benchmark_averages"] = averages
    benchmark_rows = st.session_state.get("benchmark_rows")
    averages = st.session_state.get("benchmark_averages")
    if benchmark_rows and averages:
        render_table(
            benchmark_rows,
            "Repeated BST and B-tree query and postings retrieval timings for each submitted query.",
        )
        st.subheader("Average across submitted queries")
        render_table(
            averages,
            "Average query search and postings retrieval times for the two dictionary structures.",
        )
        search_winner = min(
            averages, key=lambda row: float(row["mean query search (µs)"])
        )["tree"]
        retrieval_winner = min(
            averages, key=lambda row: float(row["mean postings retrieval (µs)"])
        )["tree"]
        st.info(
            f"On this run, {search_winner} had the lower mean key-search time and "
            f"{retrieval_winner} had the lower mean postings-retrieval time. "
            "Microsecond results vary with machine load, tree shape, and vocabulary size."
        )
    else:
        st.info("Submit several terms to run the measured comparison and display per-query results.")

with tabs[4]:
    st.header("Tolerant retrieval")
    st.caption(
        "Wildcard patterns use a 2-gram candidate index and exact pattern verification. "
        "Spelling suggestions use Levenshtein edit distance."
    )
    with st.form("tolerant_form"):
        wildcard_pattern = st.text_input(
            "Wildcard query (* for any sequence, ? for one character)",
            value="franken*",
            key="wildcard_query",
            max_chars=100,
        )
        spelling_query = st.text_input(
            "Word to correct",
            value="frankenstien",
            help="Suggestions within two edits are ranked by edit distance and document frequency.",
            key="spelling_query",
            max_chars=60,
        )
        tolerant_submitted = st.form_submit_button(
            "Run tolerant retrieval",
            icon=":material/manage_search:",
            key="tolerant_submit",
        )
    if tolerant_submitted:
        case_sensitive = not lowercase and normalizer == "None"
        if not wildcard_pattern.strip():
            st.warning("Enter a wildcard pattern.")
        else:
            wildcard_matches, candidate_count = wildcard_search(
                engine.vocabulary,
                wildcard_pattern.strip(),
                limit=len(engine.vocabulary),
                case_sensitive=case_sensitive,
            )
            st.subheader("Wildcard and k-gram result")
            st.write(f"Matches: {', '.join(wildcard_matches) if wildcard_matches else 'none'}")
            st.caption(
                f"The 2-gram index reduced verification to {candidate_count:,} candidate term(s) "
                f"from {len(engine.vocabulary):,} indexed terms."
            )
            render_term_documents(
                engine, wildcard_matches, "Documents containing the displayed wildcard-matched terms.",
            )
        spelling_terms = tokenize(
            spelling_query, lowercase=lowercase, remove_stopwords=False,
            split_hyphens=split_hyphens, normalizer=normalizer,
        )
        if spelling_query.strip() and len(spelling_terms) != 1:
            st.warning("Enter one searchable word for spelling correction.")
        elif spelling_terms:
            normalized_spelling = spelling_terms[0]
            suggestions = spelling_suggestions(
                engine.vocabulary,
                normalized_spelling,
                {term: len(postings) for term, postings in engine.inverted.items()},
                case_sensitive=case_sensitive,
            )
            st.subheader("Edit-distance spelling suggestions")
            if normalized_spelling in engine.vocabulary:
                st.success(f"“{normalized_spelling}” is already in the indexed vocabulary.")
                render_term_documents(
                    engine, [normalized_spelling], "Documents containing the indexed word.",
                )
            elif suggestions:
                render_table(
                    [
                        {"suggestion": word, "edit distance": distance}
                        for word, distance in suggestions
                    ],
                    f"Spelling suggestions for {normalized_spelling}, ranked by edit distance.",
                )
                render_term_documents(
                    engine, [word for word, _ in suggestions],
                    "Documents containing one or more of the suggested terms.",
                )
            else:
                st.info("No vocabulary term was found within two edits.")

with tabs[5]:
    st.header("Inferences and discussion")
    st.subheader("Stemming versus lemmatization")
    collection_key = upload_signature if uploaded_files else "sample"
    if st.session_state.get("judgment_collection") != collection_key:
        st.session_state["judgment_collection"] = collection_key
        st.session_state["manual_judgments"] = []
    sample_topics = [
        ("pride prejudice", "pride-and-prejudice"),
        ("frankenstein", "frankenstein"),
        ("alice wonderland", "alice-in-wonderland"),
        ("sherlock holmes", "sherlock-holmes"),
    ]
    sample_judgments = [
        (query, {index for index, document in enumerate(documents) if f"_{work}_excerpt" in document.name})
        for query, work in sample_topics
    ] if not uploaded_files else []
    if sample_judgments:
        author_documents = {"01_pride-and-prejudice_excerpt01.txt", "19_frankenstein_excerpt19.pdf"}
        sample_judgments.append((
            "author", {index for index, document in enumerate(documents) if document.name in author_documents}
        ))
    judgment_options = ["Sample judgments", "Manual judgments"] if sample_judgments else ["Manual judgments"]
    judgment_mode = st.selectbox("Relevance judgments", judgment_options, key="judgment_mode")
    if judgment_mode == "Sample judgments":
        judgments = sample_judgments
        st.caption(
            "Four queries ask for excerpts from a named work, using source-work labels in file names. "
            "The fifth asks for the noun author or authors (not authority), using two manually reviewed "
            "documents. This small, task-specific set is not a general semantic benchmark."
        )
    else:
        st.caption(
            "Inspect the collection and label all relevant documents for each query independently of "
            "the search results. Unselected documents are treated as non-relevant."
        )
        document_options = {
            f"{index + 1}: {document.name}": index for index, document in enumerate(documents)
        }
        with st.form("judgment_form"):
            judged_query = st.text_input("Judged query", key="judged_query", max_chars=200)
            relevant_documents = st.multiselect(
                "Relevant documents", list(document_options), key="relevant_documents",
            )
            add_judgment = st.form_submit_button("Add or update judgment", key="add_judgment")
        if add_judgment:
            if not judged_query.strip() or not relevant_documents:
                st.warning("Enter a query and select at least one relevant document.")
            else:
                manual = [
                    item for item in st.session_state["manual_judgments"]
                    if item[0].casefold() != judged_query.strip().casefold()
                ]
                manual.append((judged_query.strip(), {document_options[name] for name in relevant_documents}))
                st.session_state["manual_judgments"] = manual
        if st.button("Clear manual judgments", key="clear_judgments"):
            st.session_state["manual_judgments"] = []
        judgments = st.session_state["manual_judgments"]

    quality_inference = "Add judged queries to determine whether preprocessing improves retrieval quality."
    normalization_inference = "Add judged queries to compare stemming with lemmatization."
    if judgments:
        render_table(
            [
                {
                    "query": query,
                    "relevant documents": len(relevant),
                    "document names": ", ".join(documents[index].name for index in sorted(relevant)),
                }
                for query, relevant in judgments
            ],
            "Evaluation queries and independently identified relevant documents.",
        )
        quality_key = (
            collection_key, lowercase, split_hyphens,
            tuple((query, tuple(sorted(relevant))) for query, relevant in judgments),
        )
        if st.session_state.get("quality_key") != quality_key:
            st.session_state["quality_results"] = compare_normalizers(
                documents, judgments, lowercase=lowercase, split_hyphens=split_hyphens,
            )
            st.session_state["quality_key"] = quality_key
        quality_rows, quality_details = st.session_state["quality_results"]
        st.caption(
            "Boolean OR retrieval considers all documents. Macro F1 is the mean of per-query F1; "
            "each configuration uses the same judgments, case and hyphen settings."
        )
        render_table(quality_rows, "Macro precision, recall and F1 for each preprocessing configuration.")
        with st.expander("Per-query retrieval measurements"):
            render_table(quality_details, "Per-query relevant and retrieved counts, precision, recall and F1.")
        best_score = max(float(row["macro F1"]) for row in quality_rows)
        winners = [
            f"{row['normalizer']} (stop words {'removed' if row['stop words removed'] else 'retained'})"
            for row in quality_rows if abs(float(row["macro F1"]) - best_score) < 1e-12
        ]
        quality_inference = (
            f"The highest macro F1 on these judgments is {best_score:.3f}: {', '.join(winners)}. "
            "Equal scores are ties; this conclusion applies only to the evaluated queries and judgments."
        )
        stem = next(row for row in quality_rows if row["normalizer"] == "Porter stemming"
                    and row["stop words removed"] == remove_stopwords)
        lemma = next(row for row in quality_rows if row["normalizer"] == "Rule-based lemmatization"
                     and row["stop words removed"] == remove_stopwords)
        stem_f1, lemma_f1 = float(stem["macro F1"]), float(lemma["macro F1"])
        if abs(stem_f1 - lemma_f1) < 1e-12:
            normalization_inference = f"Stemming and lemmatization tie at macro F1 {stem_f1:.3f}."
        else:
            better = "Stemming" if stem_f1 > lemma_f1 else "Lemmatization"
            normalization_inference = (
                f"{better} scores higher with the current stop-word setting "
                f"(stemming {stem_f1:.3f}; lemmatization {lemma_f1:.3f})."
            )
    benchmark_averages = st.session_state.get("benchmark_averages")
    if benchmark_averages:
        benchmark_search_winner = min(
            benchmark_averages,
            key=lambda row: float(row["mean query search (µs)"]),
        )["tree"]
        tree_inference = (
            f"The last submitted benchmark measured {benchmark_search_winner} as faster "
            "for mean key search; see its per-query and retrieval timings above."
        )
    else:
        tree_inference = "Run the multi-query benchmark in the dictionary tab to compare tree timings."
    st.subheader("Assignment questions")
    stop_tokens = sum(
        len(
            tokenize(
                document.text,
                lowercase=lowercase,
                remove_stopwords=False,
                split_hyphens=split_hyphens,
                normalizer=normalizer,
            )
        )
        for document in documents
    )
    selected_tokens = sum(map(len, engine.tokens_by_id.values()))
    reduction = (1 - selected_tokens / stop_tokens) * 100 if stop_tokens else 0
    st.markdown(
        f"""
- **Which preprocessing technique improved retrieval quality?** {quality_inference}
  The current stop-word setting changes the indexed token count by **{reduction:.1f}%**; token
  reduction alone does not establish a quality improvement.
- **Was stemming or lemmatization better?** {normalization_inference} The rule-based lemmatizer
  is intentionally lightweight and can miss irregular forms.
- **Which phrase index was more accurate?** The positional index checks adjacency and rejects the
  controlled false-positive example. Document-level biword intersection can accept separated pairs.
- **Which tree structure was faster?** {tree_inference}
- **How tolerant is retrieval?** Two-gram wildcard candidates are verified against the complete
  wildcard pattern; spelling correction suggests terms within two edits. Both display matching documents.
- **Limitations:** English-only stop words and simple rule-based lemmatization; no OCR for scanned
  PDFs; no semantic ranking; the sample judgments are few and task-specific;
  timing is sensitive to the local machine and small in-memory corpus.
- **Possible improvements:** add OCR and language detection, evaluate on judged queries with
  precision@k/recall@k, add semantic embeddings and a relevance-feedback loop, persist indexes for
  larger collections, and compare more tree shapes and corpus sizes.
"""
    )

st.divider()
source_text = (
    "Sample source: Project Gutenberg's public-domain-in-the-US plain-text ebooks "
    "for Pride and Prejudice (1342), Frankenstein (84), Alice's Adventures in Wonderland (11), "
    "and The Adventures of Sherlock Holmes (1661). See README.md for source URLs and notes."
)
st.caption(source_text)
if SAMPLE_ARCHIVE.exists():
    st.download_button(
        "Download the 50-document sample ZIP",
        data=SAMPLE_ARCHIVE.read_bytes(),
        file_name=SAMPLE_ARCHIVE.name,
        mime="application/zip",
        icon=":material/download:",
    )
