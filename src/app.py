
import hashlib
import logging
import re
import tempfile
from html import escape
from pathlib import Path

import pymupdf
import streamlit as st

from dashboard import (
    render_coverage_details,
    render_comparison_workspace
)

from chat_assistant import (
    GROQ_MODEL,
    ask_hosted_model,
    build_comparison_context,
    is_hosted_model_configured,
    test_hosted_connection
)

from rule_extractor import extract_policy


# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="PolicyCompare AI | Document Intelligence",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded"
)

logging.basicConfig(level=logging.INFO)


# =========================================================
# CUSTOM CSS
# =========================================================

st.markdown("""
<style>

.stApp {
    background-color: #F4F7FB;
    color: #1E293B;
}

[data-testid="stHeader"] {
    background-color: rgba(244, 247, 251, 0.95);
}

[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #DCE5EE;
    box-shadow: 2px 0 12px rgba(30, 41, 59, 0.04);
}

[data-testid="stSidebar"] * {
    color: #243447;
}

.metric-card {
    background: linear-gradient(135deg, #FFFFFF, #F6FAFC);
    border: 1px solid #D8E3EC;
    border-radius: 12px;
    padding: 20px;
    min-height: 110px;
    box-shadow: 0 2px 8px rgba(30, 41, 59, 0.05);
}

.metric-label {
    color: #64748B;
    font-size: 13px;
}

.metric-value {
    color: #0F766E;
    font-size: 28px;
    font-weight: 700;
    margin-top: 8px;
}

.document-card {
    background-color: #FFFFFF;
    border: 1px solid #D8E3EC;
    border-radius: 12px;
    padding: 16px;
    margin-bottom: 12px;
    box-shadow: 0 2px 8px rgba(30, 41, 59, 0.04);
}

.upload-card {
    background-color: #FFFFFF;
    border: 1px solid #D8E3EC;
    border-radius: 10px;
    padding: 10px 12px;
    margin-bottom: 8px;
    box-shadow: 0 1px 5px rgba(30, 41, 59, 0.04);
}

.upload-name {
    color: #1E293B;
    font-size: 13px;
    font-weight: 600;
    line-height: 1.3;
    overflow-wrap: anywhere;
    margin-bottom: 5px;
}

.upload-meta {
    color: #64748B;
    font-size: 11px;
}

.summary-table-wrapper {
    overflow-x: auto;
    border: 1px solid #D8E3EC;
    border-radius: 10px;
    box-shadow: 0 2px 8px rgba(30, 41, 59, 0.04);
}

.summary-table {
    width: 100%;
    border-collapse: collapse;
    background-color: #FFFFFF;
    color: #243447;
    font-size: 13px;
}

.summary-table th,
.summary-table td {
    padding: 10px 12px;
    border-bottom: 1px solid #E2E8F0;
    text-align: left;
}

.summary-table th {
    background-color: #EDF3F8;
    color: #475569;
    font-weight: 600;
}

.summary-table tbody tr:nth-child(even) {
    background-color: #F8FAFC;
}

.summary-table tbody tr:last-child td {
    border-bottom: 0;
}

.coverage-matrix-wrapper {
    overflow-x: auto;
    background-color: #FFFFFF;
    border: 1px solid #D8E3EC;
    border-radius: 14px;
    box-shadow: 0 3px 12px rgba(30, 41, 59, 0.05);
}

.coverage-matrix {
    width: max-content;
    min-width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    color: #243447;
    font-size: 13px;
}

.coverage-matrix th,
.coverage-matrix td {
    min-width: 160px;
    max-width: 180px;
    padding: 14px;
    border-right: 1px solid #E5EBF1;
    border-bottom: 1px solid #E5EBF1;
    text-align: left;
    vertical-align: top;
}

.coverage-matrix th {
    background: #EDF4F7;
    color: #334155;
    font-size: 12px;
    font-weight: 700;
}

.coverage-matrix th:first-child,
.coverage-matrix td:first-child {
    position: sticky;
    left: 0;
    min-width: 180px;
    max-width: 180px;
}

.coverage-matrix th:first-child {
    z-index: 2;
    background: #E7F0F4;
}

.coverage-matrix td:first-child {
    z-index: 1;
    background: #FFFFFF;
}

.coverage-matrix tbody tr:nth-child(even) td {
    background-color: #FAFCFD;
}

.coverage-matrix tbody tr:nth-child(even) td:first-child {
    background-color: #F7FAFC;
}

.coverage-matrix th:last-child,
.coverage-matrix td:last-child {
    border-right: 0;
}

.coverage-matrix tbody tr:last-child td {
    border-bottom: 0;
}

.coverage-heading {
    display: flex;
    min-height: 48px;
    flex-direction: column;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
}

.coverage-status {
    display: inline-flex;
    padding: 3px 8px;
    border-radius: 999px;
    font-size: 10px;
    font-weight: 700;
    line-height: 1.2;
}

.coverage-match {
    background: #E6F4F1;
    color: #0F766E;
}

.coverage-different {
    background: #FEF3C7;
    color: #A16207;
}

.coverage-incomplete {
    background: #EEF2F6;
    color: #475569;
}

.coverage-company {
    color: #1E293B;
    font-size: 14px;
    font-weight: 700;
    line-height: 1.35;
}

.coverage-cell {
    display: flex;
    min-height: 125px;
    flex-direction: column;
    gap: 7px;
}

.coverage-detail {
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.coverage-detail-label {
    color: #64748B;
    font-size: 10px;
    line-height: 1.2;
    text-transform: uppercase;
}

.coverage-detail-value {
    color: #243447;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.35;
    overflow-wrap: anywhere;
}

.coverage-missing {
    color: #94A3B8;
    font-size: 12px;
    font-style: italic;
}

.compact-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
    margin-bottom: 10px;
}

.compact-card {
    padding: 8px 10px;
    margin-bottom: 0;
}

.compact-title {
    color: #1E293B;
    font-size: 13px;
    font-weight: 600;
    line-height: 1.2;
}

.compact-label {
    color: #64748B;
    font-size: 10px;
    line-height: 1.2;
}

.compact-value {
    color: #243447;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.25;
    overflow-wrap: anywhere;
}

.compact-field-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 4px;
}

.confidence-badge {
    display: inline-flex;
    flex-shrink: 0;
    padding: 2px 6px;
    border-radius: 999px;
    font-size: 9px;
    font-weight: 700;
    line-height: 1.3;
    white-space: nowrap;
}

.confidence-high {
    color: #0F766E;
    background-color: #E6F4F1;
}

.confidence-medium {
    color: #A16207;
    background-color: #FEF3C7;
}

.confidence-low {
    color: #B91C1C;
    background-color: #FEE2E2;
}

.compact-record-fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 4px 8px;
    margin-top: 5px;
}

@media (max-width: 700px) {
    .compact-grid {
        grid-template-columns: 1fr;
    }
}

.status-success {
    color: #0F766E;
    font-weight: 600;
}

.status-warning {
    color: #B45309;
    font-weight: 600;
}

.stButton > button {
    background: linear-gradient(90deg, #0F766E, #0B8F80);
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    font-weight: 600;
    min-height: 46px;
    box-shadow: 0 2px 5px rgba(15, 118, 110, 0.18);
}

.stButton > button:hover {
    background: #0B6B63;
    color: #FFFFFF;
    border: none;
}

[data-testid="stSidebar"] [data-testid="stRadio"] > div {
    gap: 8px;
}

[data-testid="stSidebar"] input[type="radio"] {
    accent-color: #0F766E;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label {
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 8px 10px;
    transition: background-color 120ms ease, border-color 120ms ease;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background-color: #F0F7F6;
    border-color: #D7E9E5;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
    background-color: #E6F4F1;
    border-color: #B8DAD5;
}

[data-testid="stMetric"] {
    background-color: #FFFFFF;
    border: 1px solid #D8E3EC;
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: 0 2px 8px rgba(30, 41, 59, 0.04);
}

[data-testid="stPlotlyChart"],
[data-testid="stDataFrame"] {
    background-color: #FFFFFF;
    border: 1px solid #D8E3EC;
    border-radius: 12px;
    padding: 6px;
    box-shadow: 0 2px 8px rgba(30, 41, 59, 0.04);
}

.page-hero {
    background: linear-gradient(120deg, #FFFFFF 0%, #EFF8F7 100%);
    border: 1px solid #D8E3EC;
    border-left: 4px solid #0F766E;
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 20px;
    box-shadow: 0 3px 12px rgba(30, 41, 59, 0.04);
}

.page-eyebrow {
    color: #0F766E;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    margin-bottom: 4px;
}

.page-hero h1 {
    color: #1E293B;
    font-size: 28px;
    line-height: 1.2;
    margin: 0;
}

.page-hero p {
    color: #64748B;
    font-size: 14px;
    margin: 6px 0 0;
}

[data-testid="stFileUploader"] {
    background-color: #F8FAFC;
    border: 1px dashed #8AAEAB;
    border-radius: 12px;
    padding: 12px;
}

[data-testid="stFileUploader"] [data-testid="stWidgetLabel"],
[data-testid="stFileUploader"] [data-testid="stWidgetLabel"] *,
[data-testid="stFileUploader"] label {
    color: #334155 !important;
}

[data-testid="stFileUploaderDropzone"] {
    background-color: #F8FAFC !important;
    border-color: #8AAEAB !important;
    color: #334155 !important;
}

[data-testid="stFileUploaderDropzone"] * {
    color: #334155 !important;
}

[data-testid="stFileUploaderDropzone"] button {
    background-color: #FFFFFF !important;
    border: 1px solid #CBD5E1 !important;
    color: #0F766E !important;
}

[data-testid="stFileUploaderFile"] {
    background-color: #FFFFFF !important;
    border: 1px solid #D8E3EC !important;
    color: #243447 !important;
}

[data-testid="stFileUploaderFile"] * {
    color: #243447 !important;
}

[data-testid="stFileChip"] {
    background-color: #FFFFFF !important;
    border: 1px solid #D8E3EC !important;
    color: #243447 !important;
}

[data-testid="stFileChip"] *,
[data-testid="stFileChipName"] {
    color: #243447 !important;
}

[data-testid="stFileChipDeleteBtn"] {
    color: #64748B !important;
}

[data-baseweb="select"] > div {
    background-color: #FFFFFF;
    border-color: #CBD5E1;
    color: #243447;
}

[data-testid="stExpander"] {
    background-color: #FFFFFF;
    border: 1px solid #D8E3EC;
    border-radius: 10px;
}

hr {
    border-color: #DCE5EE;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# SESSION STATE
# =========================================================

if "extracted_documents" not in st.session_state:
    st.session_state.extracted_documents = []

if "upload_signature" not in st.session_state:
    st.session_state.upload_signature = None

if "comparison_chat_messages" not in st.session_state:
    st.session_state.comparison_chat_messages = []

if "comparison_chat_context" not in st.session_state:
    st.session_state.comparison_chat_context = None


# =========================================================
# PDF PAGE PREVIEW
# =========================================================

def render_pdf_page(pdf_bytes, page_number):

    with pymupdf.open(
        stream=pdf_bytes,
        filetype="pdf"
    ) as document:

        if page_number < 0 or page_number >= len(document):
            raise ValueError("Invalid PDF page number.")

        page = document[page_number]

        pix = page.get_pixmap(
            matrix=pymupdf.Matrix(1.5, 1.5),
            alpha=False
        )

        return pix.tobytes("png")


def extract_pdf_text_from_bytes(pdf_bytes):

    with pymupdf.open(
        stream=pdf_bytes,
        filetype="pdf"
    ) as document:

        return "\n".join(
            page.get_text("text") for page in document
        )


# =========================================================
# COMPARISON CHAT
# =========================================================

def render_comparison_chat(documents):

    st.subheader("Comparison Assistant")

    st.caption(
        f"Model: `{GROQ_MODEL}`. Chat sends extracted policy fields "
        "and your messages to GroqCloud only after consent."
    )

    if not is_hosted_model_configured():

        st.warning(
            "Set the GROQ_API_KEY environment variable and restart "
            "the app to enable the hosted model."
        )

    # -----------------------------------------------------
    # TEST GROQ CONNECTION
    # -----------------------------------------------------

    if st.button(
        "Test Groq connection (sends no document data)",
        disabled=not is_hosted_model_configured()
    ):

        with st.spinner("Testing the hosted model connection..."):

            try:

                test_answer = test_hosted_connection()

            except Exception as error:

                logging.exception(
                    "Groq connection test failed."
                )

                st.error(
                    f"Groq connection failed: {error}"
                )

            else:

                st.success(
                    f"Groq connection succeeded: {test_answer}"
                )

    if not documents:

        st.info(
            "Upload and extract at least one declaration "
            "before asking questions."
        )

        return

    # -----------------------------------------------------
    # BUILD COMPARISON CONTEXT
    # -----------------------------------------------------

    context = build_comparison_context(documents)

    context_key = (GROQ_MODEL, context)

    if context_key != st.session_state.comparison_chat_context:

        st.session_state.comparison_chat_messages = []

        st.session_state.comparison_chat_context = context_key

    # -----------------------------------------------------
    # USER CONSENT
    # -----------------------------------------------------

    consent = st.checkbox(
        "I agree to send extracted policy fields, uploaded document "
        "names, and my questions to GroqCloud for answers.",
        key="comparison_chat_cloud_consent"
    )

    # -----------------------------------------------------
    # DISPLAY CHAT HISTORY
    # -----------------------------------------------------

    for message in st.session_state.comparison_chat_messages:

        with st.chat_message(message["role"]):

            st.markdown(message["content"])

    # -----------------------------------------------------
    # CHAT INPUT
    # -----------------------------------------------------

    question = st.chat_input(
        "Ask about premiums, coverages, or adjustments",
        disabled=not (
            consent and is_hosted_model_configured()
        )
    )

    if question:

        st.session_state.comparison_chat_messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):

            st.markdown(question)

        with st.chat_message("assistant"):

            with st.spinner(
                "Checking the extracted comparison..."
            ):

                prior_messages = (
                    st.session_state.comparison_chat_messages[:-1]
                )

                history = []

                pending_user_message = None

                for message in prior_messages:

                    if message["role"] == "user":

                        pending_user_message = message

                    elif (
                        message["role"] == "assistant"
                        and pending_user_message
                    ):

                        history.extend([
                            pending_user_message,
                            message
                        ])

                        pending_user_message = None

                try:

                    answer = ask_hosted_model(
                        question,
                        context,
                        history=history[-6:]
                    )

                except Exception as error:

                    logging.exception(
                        "Groq chatbot request failed."
                    )

                    st.error(
                        f"Unable to generate an answer from Groq: {error}"
                    )

                    st.info(
                        "Check the terminal for the complete error details. "
                        "The Streamlit width warning, if present, is "
                        "separate from this API error."
                    )

                else:

                    st.session_state.comparison_chat_messages.append({
                        "role": "assistant",
                        "content": answer
                    })

                    st.markdown(answer)


# =========================================================
# FIELD CONFIDENCE
# =========================================================

def estimate_field_confidence(value, source_text):

    if value is None or str(value).strip().casefold() in (
        "",
        "not identified"
    ):

        return 0

    normalized_value = " ".join(
        str(value).casefold().split()
    )

    normalized_source = " ".join(
        source_text.casefold().split()
    )

    if not normalized_source:

        return 0

    if normalized_value in normalized_source:

        return 98

    compact_value = re.sub(
        r"[^a-z0-9]",
        "",
        normalized_value
    )

    compact_source = re.sub(
        r"[^a-z0-9]",
        "",
        normalized_source
    )

    if len(compact_value) >= 4 and compact_value in compact_source:

        return 93

    return 55


def confidence_badge(score):

    level = (
        "high" if score >= 90
        else "medium" if score >= 70
        else "low"
    )

    return (
        f'<span class="confidence-badge confidence-{level}" '
        'title="Heuristic source-text match, not a calibrated probability">'
        f'{score}%</span>'
    )


# =========================================================
# RULE-BASED EXTRACTION
# =========================================================

def process_uploaded_pdf(uploaded_file):

    pdf_bytes = uploaded_file.getvalue()

    temp_path = None

    try:

        with tempfile.NamedTemporaryFile(
            suffix=".pdf",
            delete=False
        ) as temp_file:

            temp_file.write(pdf_bytes)

            temp_path = Path(temp_file.name)

        policy = extract_policy(temp_path)

        policy["source_document"] = uploaded_file.name

        policy["pdf_bytes"] = pdf_bytes

        return policy

    finally:

        if temp_path and temp_path.exists():

            temp_path.unlink()


# =========================================================
# REUSABLE FIELD CARDS
# =========================================================

def display_compact_fields(fields, source_text):

    cards = []

    for label, value in fields:

        value_text = (
            value if value not in (None, "")
            else "Not identified"
        )

        score = estimate_field_confidence(
            value,
            source_text
        )

        cards.append(
            '<div class="document-card compact-card">'
            '<div class="compact-field-heading">'
            f'<div class="compact-label">{escape(str(label))}</div>'
            f'{confidence_badge(score)}'
            '</div>'
            f'<div class="compact-value">{escape(str(value_text))}</div>'
            '</div>'
        )

    st.markdown(
        f'<div class="compact-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True
    )


def display_compact_records(records, source_text):

    cards = []

    for title, fields in records:

        title_text = (
            title if title not in (None, "")
            else "Not identified"
        )

        field_scores = [
            estimate_field_confidence(title, source_text)
        ]

        field_markup = []

        for label, value in fields:

            value_text = (
                value if value not in (None, "")
                else "Not identified"
            )

            field_scores.append(
                estimate_field_confidence(
                    value,
                    source_text
                )
            )

            field_markup.append(
                f'<div>'
                f'<div class="compact-label">{escape(str(label))}</div>'
                f'<div class="compact-value">{escape(str(value_text))}</div>'
                '</div>'
            )

        record_score = round(
            sum(field_scores) / len(field_scores)
        )

        cards.append(
            '<div class="document-card compact-card">'
            '<div class="compact-field-heading">'
            f'<div class="compact-title">{escape(str(title_text))}</div>'
            f'{confidence_badge(record_score)}'
            '</div>'
            '<div class="compact-record-fields">'
            f'{"".join(field_markup)}</div>'
            '</div>'
        )

    st.markdown(
        f'<div class="compact-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True
    )


# =========================================================
# DOCUMENT SUMMARY TABLE
# =========================================================

def display_summary_table(documents):

    headers = (
        "Document",
        "Insurer",
        "Policy Number",
        "Coverages",
        "Adjustments",
        "Status"
    )

    header_markup = "".join(
        f"<th>{escape(header)}</th>"
        for header in headers
    )

    rows = []

    for doc in documents:

        values = (
            doc.get("source_document", "Unknown"),
            doc.get("insurer_name") or "Not identified",
            doc.get("policy_number") or "Not identified",
            len(doc.get("coverages", [])),
            len(doc.get("premium_adjustments", [])),
            (
                "Review Required"
                if doc.get("review_required")
                else "Validated"
            )
        )

        cells = "".join(
            f"<td>{escape(str(value))}</td>"
            for value in values
        )

        rows.append(f"<tr>{cells}</tr>")

    st.markdown(
        '<div class="summary-table-wrapper">'
        '<table class="summary-table">'
        f'<thead><tr>{header_markup}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody>'
        '</table></div>',
        unsafe_allow_html=True
    )


# =========================================================
# SIDEBAR
# =========================================================

with st.sidebar:

    st.markdown(
        """
        <h2 style="color:#0F766E;">
            ◈ PolicyCompare AI
        </h2>
        """,
        unsafe_allow_html=True
    )

    st.caption("INSURANCE DOCUMENT INTELLIGENCE")

    st.divider()

    st.markdown("### Pages")

    current_page = st.radio(
        "Choose a page",
        options=[
            "Upload Declaration Pages",
            "Compare Documents",
            "Coverage Details",
            "Comparison Chat"
        ],
        format_func=lambda page: {
            "Upload Declaration Pages": f"📄  {page}",
            "Compare Documents": f"📊  {page}",
            "Coverage Details": f"🛡️  {page}",
            "Comparison Chat": f"💬  {page}"
        }[page],
        key="active_page",
        label_visibility="collapsed"
    )

    st.divider()

    st.markdown("### System Status")

    st.markdown(
        """
        <p style="color:#0F766E;">
            ● Rule-based extraction ready
        </p>
        """,
        unsafe_allow_html=True
    )

    st.caption("PolicyCompare AI | Hackathon Edition")


# =========================================================
# COMPARE DOCUMENTS PAGE
# =========================================================

if current_page == "Compare Documents":

    st.markdown(
        """
        <div class="page-hero">
            <div class="page-eyebrow">Policy comparison</div>
            <h1>Comparison Workspace</h1>
            <p>
                Compare premiums and coverage details while asking
                questions about your declarations.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    documents = st.session_state.extracted_documents

    chart_column, chat_column = st.columns(
        [2, 1],
        gap="large"
    )

    with chart_column:

        render_comparison_workspace(documents)

    with chat_column:

        render_comparison_chat(documents)

    st.stop()


# =========================================================
# COVERAGE DETAILS PAGE
# =========================================================

if current_page == "Coverage Details":

    st.markdown(
        """
        <div class="page-hero">
            <div class="page-eyebrow">Coverage comparison</div>
            <h1>Coverage Details</h1>
            <p>
                Compare coverage limits, deductibles, and premiums
                for each company.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    render_coverage_details(
        st.session_state.extracted_documents
    )

    st.stop()


# =========================================================
# COMPARISON CHAT PAGE
# =========================================================

if current_page == "Comparison Chat":

    st.markdown(
        """
        <div class="page-hero">
            <div class="page-eyebrow">Ask your documents</div>
            <h1>Comparison Chat</h1>
            <p>
                Ask about premiums, coverage, deductibles, and adjustments
                across the declarations you extracted.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    render_comparison_chat(
        st.session_state.extracted_documents
    )

    st.stop()


# =========================================================
# UPLOAD AND EXTRACT PAGE
# =========================================================

st.markdown(
    """
    <div class="page-hero">
        <div class="page-eyebrow">Document intake</div>
        <h1>Upload Declaration Pages</h1>
        <p>
            Upload, extract, and review insurance declaration PDFs.
        </p>
    </div>
    """,
    unsafe_allow_html=True
)

uploaded_files = st.file_uploader(
    "Upload declaration pages (PDF)",
    type=["pdf"],
    accept_multiple_files=True,
    help="Upload one or more PDF declaration documents.",
    key="pdf_uploader"
)


# =========================================================
# UPLOADED DOCUMENTS
# =========================================================

if uploaded_files:

    st.markdown("#### Uploaded Documents")

    cols = st.columns(3)

    for index, file in enumerate(uploaded_files):

        with cols[index % 3]:

            st.markdown(
                '<div class="upload-card">'
                f'<div class="upload-name">📄 {escape(file.name)}</div>'
                f'<div class="upload-meta">{file.size / 1024:.1f} KB '
                '<span class="status-success">'
                '● Ready for extraction'
                '</span></div></div>',
                unsafe_allow_html=True
            )

    st.markdown("")

    # -----------------------------------------------------
    # DETECT UPLOAD CHANGES USING FILE CONTENT
    # -----------------------------------------------------

    signature = tuple(
        (
            file.name,
            file.size,
            hashlib.sha256(file.getvalue()).hexdigest()
        )
        for file in uploaded_files
    )

    if signature != st.session_state.upload_signature:

        st.session_state.extracted_documents = []

        st.session_state.upload_signature = signature

        st.session_state.comparison_chat_messages = []

        st.session_state.comparison_chat_context = None

    # -----------------------------------------------------
    # EXTRACTION BUTTON
    # -----------------------------------------------------

    if st.button(
        "⚡ Extract Documents",
        width="stretch"
    ):

        extracted_documents = []

        errors = []

        progress = st.progress(0)

        status = st.empty()

        for index, file in enumerate(uploaded_files):

            try:

                status.write(
                    f"Extracting: {file.name}"
                )

                policy = process_uploaded_pdf(file)

                extracted_documents.append(policy)

                logging.info(
                    "Successfully extracted %s",
                    file.name
                )

            except Exception as error:

                errors.append(
                    f"{file.name}: {str(error)}"
                )

                logging.exception(
                    "Extraction failed for %s",
                    file.name
                )

            progress.progress(
                (index + 1) / len(uploaded_files)
            )

        st.session_state.extracted_documents = (
            extracted_documents
        )

        st.session_state.comparison_chat_messages = []

        st.session_state.comparison_chat_context = None

        status.empty()

        progress.empty()

        if extracted_documents:

            st.success(
                f"Successfully extracted "
                f"{len(extracted_documents)} document(s)."
            )

        for error in errors:

            st.error(error)

        if not extracted_documents:

            st.warning(
                "No documents could be extracted."
            )


# =========================================================
# EXTRACTION RESULTS
# =========================================================

documents = st.session_state.extracted_documents

if documents:

    st.divider()

    st.markdown("## Extraction Results")

    # -----------------------------------------------------
    # SUMMARY METRICS
    # -----------------------------------------------------

    total_pages = 0

    for doc in documents:

        with pymupdf.open(
            stream=doc["pdf_bytes"],
            filetype="pdf"
        ) as pdf_document:

            total_pages += len(pdf_document)

    total_coverages = sum(
        len(doc.get("coverages", []))
        for doc in documents
    )

    col1, col2, col3 = st.columns(3)

    with col1:

        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">
                    Documents processed
                </div>
                <div class="metric-value">
                    {len(documents)}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col2:

        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">
                    Total pages processed
                </div>
                <div class="metric-value">
                    {total_pages}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col3:

        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">
                    Coverage records extracted
                </div>
                <div class="metric-value">
                    {total_coverages}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    # -----------------------------------------------------
    # DOCUMENT SELECTION
    # -----------------------------------------------------

    st.markdown("### Document Review")

    selected_index = st.selectbox(
        "Select a document to review",
        options=range(len(documents)),
        format_func=lambda i: documents[i]["source_document"],
        key="selected_document"
    )

    selected = documents[selected_index]

    source_text = extract_pdf_text_from_bytes(
        selected["pdf_bytes"]
    )

    # -----------------------------------------------------
    # SIDE-BY-SIDE LAYOUT
    # -----------------------------------------------------

    source_col, detail_col = st.columns(
        [1.15, 1],
        gap="large"
    )

    # =====================================================
    # LEFT PANEL: SOURCE PDF
    # =====================================================

    with source_col:

        st.markdown("### Source Document")

        st.caption(
            f"{selected['source_document']} | "
            "Original uploaded PDF"
        )

        pdf_bytes = selected["pdf_bytes"]

        with pymupdf.open(
            stream=pdf_bytes,
            filetype="pdf"
        ) as pdf_document:

            page_count = len(pdf_document)

        if page_count > 1:

            page_number = st.selectbox(
                "Select PDF page",
                options=range(page_count),
                format_func=lambda x: f"Page {x + 1}",
                key=f"page_selector_{selected_index}"
            )

        else:

            page_number = 0

        try:

            image_bytes = render_pdf_page(
                pdf_bytes,
                page_number
            )

            st.image(
                image_bytes,
                width="stretch"
            )

        except Exception as error:

            logging.exception(
                "Unable to display PDF preview."
            )

            st.error(
                f"Unable to display PDF preview: {error}"
            )

    # =====================================================
    # RIGHT PANEL: EXTRACTED DETAILS
    # =====================================================

    with detail_col:

        st.markdown("### Extracted Fields")

        st.caption(
            "Confidence estimates reflect matches to source PDF text; "
            "they are heuristic, not calibrated probabilities."
        )

        info = selected

        vehicle = info.get("vehicle") or {}

        vehicle_text = "Not identified"

        if vehicle:

            parts = [
                str(vehicle.get("year") or ""),
                str(vehicle.get("make") or ""),
                str(vehicle.get("model") or "")
            ]

            vehicle_text = " ".join(
                part for part in parts if part
            ) or "Not identified"

        display_compact_fields(
            [
                ("Insurer", info.get("insurer_name")),
                ("Policy Number", info.get("policy_number")),
                ("Named Insured", info.get("named_insured")),
                ("Policy Term", info.get("policy_term")),
                ("Term Length", info.get("term_length")),
                ("State / Jurisdiction", info.get("state")),
                ("Vehicle", vehicle_text)
            ],
            source_text
        )

        # -------------------------------------------------
        # COVERAGE DETAILS
        # -------------------------------------------------

        st.markdown("#### Coverage Details")

        coverages = selected.get("coverages", [])

        if coverages:

            display_compact_records(
                [
                    (
                        item.get("coverage_name"),
                        [
                            ("Limit", item.get("limit")),
                            ("Deductible", item.get("deductible"))
                        ]
                    )
                    for item in coverages
                ],
                source_text
            )

        else:

            st.warning(
                "No coverage details extracted."
            )

        # -------------------------------------------------
        # PREMIUM ADJUSTMENTS
        # -------------------------------------------------

        st.markdown("#### Premium Adjustments")

        adjustments = selected.get(
            "premium_adjustments",
            []
        )

        if adjustments:

            display_compact_records(
                [
                    (
                        item.get("adjustment_name"),
                        [
                            (
                                "Type",
                                item.get("adjustment_type")
                            ),
                            (
                                "Amount",
                                (
                                    f"${item['amount']:,.2f}"
                                    if item.get("amount") is not None
                                    else None
                                )
                            )
                        ]
                    )
                    for item in adjustments
                ],
                source_text
            )

        else:

            st.warning(
                "No premium adjustments extracted."
            )

        # -------------------------------------------------
        # VALIDATION
        # -------------------------------------------------

        st.markdown("#### Validation Status")

        if selected.get("review_required"):

            st.warning(
                "⚠️ Manual review required."
            )

            for reason in selected.get(
                "review_reasons",
                []
            ):

                st.write(f"• {reason}")

        else:

            st.success(
                "✓ Extraction and premium validation passed."
            )

        st.caption(
            f"Extraction status: "
            f"{selected.get('extraction_status', 'Unknown')}"
        )

    # -----------------------------------------------------
    # DOCUMENT SUMMARY
    # -----------------------------------------------------

    st.divider()

    st.markdown("### Extraction Summary")

    display_summary_table(documents)

else:

    # -----------------------------------------------------
    # EMPTY STATE
    # -----------------------------------------------------

    with st.container(border=True):

        st.markdown(
            "## 📑 No documents extracted yet"
        )

        st.write(
            "Upload your insurance declaration PDFs "
            "and click Extract Documents to begin."
        )
