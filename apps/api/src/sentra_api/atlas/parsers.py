"""Deterministic page- and table-aware parsers for Atlas document ingestion."""

import io
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import pdfplumber
from bs4 import BeautifulSoup, Tag

from sentra_api.contracts.atlas import (
    CellLocator,
    FinancialFact,
    MediaType,
    PassageRecord,
    PeriodDefinition,
    SourceManifest,
)
from sentra_api.contracts.errors import MalformedDocumentError

__all__ = ["MalformedDocumentError", "extract_document_contents"]

_METRIC_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(revenue from operations|total revenue|revenues?|sales)$", re.I), "revenue"),
    (re.compile(r"^(gross profit)$", re.I), "gross_profit"),
    (re.compile(r"^(operating profit|profit from operations|ebit)$", re.I), "operating_profit"),
    (
        re.compile(
            r"^(net profit|profit after tax|profit for the (period|year)|profit attributable.*)$",
            re.I,
        ),
        "net_profit",
    ),
    (re.compile(r"^(total expenses|expenses|cost of sales)$", re.I), "total_expenses"),
]

_FY_SHORT_RE = re.compile(r"^FY\s*(\d{2})$", re.I)
_FY_LONG_RE = re.compile(r"^FY\s*(\d{4})(?:[-/](\d{2,4}))?$", re.I)
_ENDED_MARCH_RE = re.compile(
    r"(?:(year|quarter|three\s+months|3\s+months|six\s+months|6\s+months|nine\s+months|9\s+months|twelve\s+months|12\s+months)\s+)?ended\s+(?:march\s+31|31\s+march),?\s*(\d{4})",
    re.I,
)
_BARE_YEAR_RE = re.compile(r"^(20\d{2})$")
_ISO_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_NUMBER_RE = re.compile(r"^\(?[₹$€]?\s*\(?-?\s*\d[\d,]*(?:\.\d+)?\)?\)?$")
_IGNORED_DECORATOR_TOKENS = {"-", "—", "–", "na", "n/a", "nil", "₹", "$", "€", "rs.", "rs", "*"}


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "metric"


def _normalize_metric_key(row_label: str) -> str:
    cleaned = re.sub(r"\s+", " ", row_label).strip()
    for pattern, key in _METRIC_ALIASES:
        if pattern.match(cleaned):
            return key
    return _slugify(cleaned)


def _parse_decimal(raw_text: str) -> Decimal | None:
    text = re.sub(r"\s+", "", raw_text.strip())
    if not text or text in {"-", "—", "–", "NA", "N/A", "nil", "Nil"}:
        return None
    if not _NUMBER_RE.match(text):
        return None
    if text.count("(") != text.count(")"):
        return None
    negative = "(" in text and ")" in text
    cleaned = text.replace("(", "").replace(")", "").lstrip("₹$€").replace(",", "")
    if cleaned.startswith("-"):
        negative = not negative
        cleaned = cleaned[1:]
    try:
        val = Decimal(cleaned)
    except InvalidOperation:
        return None
    if not val.is_finite():
        return None
    return -val if negative else val


def _safe_span(raw_value: object, *, max_span: int = 64) -> int:
    try:
        span = int(str(raw_value or 1).strip())
    except ValueError as exc:
        raise MalformedDocumentError(f"Invalid HTML table span attribute {raw_value!r}") from exc
    if span < 1 or span > max_span:
        raise MalformedDocumentError(f"Unsupported HTML table span {span} (must be 1..{max_span})")
    return span


def _resolve_period(
    column_label: str,
    manifest: SourceManifest,
) -> tuple[str, date | None, date]:
    col = re.sub(r"\s+", " ", column_label).strip()
    if col in manifest.period_definitions:
        defn: PeriodDefinition = manifest.period_definitions[col]
        return defn.period_label, defn.period_start, defn.period_end

    m_short = _FY_SHORT_RE.match(col)
    if m_short:
        fy_end_year = 2000 + int(m_short.group(1))
        return (
            f"FY{m_short.group(1)}",
            date(fy_end_year - 1, 4, 1),
            date(fy_end_year, 3, 31),
        )

    m_long = _FY_LONG_RE.match(col)
    if m_long:
        start_year = int(m_long.group(1))
        if m_long.group(2):
            end_part = int(m_long.group(2))
            end_year = (start_year // 100) * 100 + end_part if end_part < 100 else end_part
        else:
            end_year = start_year
        return (
            f"FY{str(end_year)[-2:]}",
            date(end_year - 1, 4, 1),
            date(end_year, 3, 31),
        )

    m_march = _ENDED_MARCH_RE.search(col)
    if m_march:
        qualifier = re.sub(r"\s+", " ", (m_march.group(1) or "").strip().lower())
        end_year = int(m_march.group(2))
        if qualifier in {"quarter", "three months", "3 months"}:
            p_start = date(end_year, 1, 1)
        elif qualifier in {"six months", "6 months"}:
            p_start = date(end_year - 1, 10, 1)
        elif qualifier in {"nine months", "9 months"}:
            p_start = date(end_year - 1, 7, 1)
        else:
            p_start = date(end_year - 1, 4, 1)
        return (
            col,
            p_start,
            date(end_year, 3, 31),
        )

    m_year = _BARE_YEAR_RE.match(col)
    if m_year:
        end_year = int(m_year.group(1))
        return (
            f"FY{str(end_year)[-2:]}",
            date(end_year - 1, 4, 1),
            date(end_year, 3, 31),
        )

    m_iso = _ISO_DATE_RE.search(col)
    if m_iso:
        parsed_end = date.fromisoformat(m_iso.group(1))
        return col, None, parsed_end

    if col == manifest.period_label and manifest.period_end is not None:
        return manifest.period_label, manifest.period_start, manifest.period_end

    raise MalformedDocumentError(
        f"Unable to resolve period bounds for table column {column_label!r}"
    )


def _detect_unit(
    header_text: str,
    manifest: SourceManifest,
) -> tuple[str, str, str]:
    lowered = header_text.lower()
    has_inr = "₹" in header_text or re.search(r"\b(?:inr|rs\.?)\b", lowered) is not None
    if has_inr and "crore" in lowered:
        return "INR", "crore", "₹ crore"
    if has_inr and "lakh" in lowered:
        return "INR", "lakh", "₹ lakh"
    if ("$" in header_text or re.search(r"\busd\b", lowered) is not None) and "million" in lowered:
        return "USD", "million", "$ million"
    return (
        manifest.default_currency,
        manifest.default_unit_scale,
        manifest.default_display_unit,
    )


def _detect_row_unit(
    row_label: str,
    table_unit: tuple[str, str, str],
) -> tuple[str, str, str]:
    """Override statement-wide money units for explicit non-monetary rows."""
    label = re.sub(r"\s+", " ", row_label).lower().strip()
    currency, _, _ = table_unit
    symbol = {"INR": "₹", "USD": "$", "EUR": "€"}.get(currency, currency)
    if re.search(
        r"\b((?:earnings|dividend|book value|net asset value)\s+per\s+(?:equity\s+)?share|(?:basic|diluted)\s+eps|eps)\b",
        label,
    ):
        return currency, "per_share", f"{symbol} per share"
    if re.search(r"\b(number of (equity )?shares|weighted average number of (equity )?shares)\b", label):
        return "NONE", "shares", "shares"
    if (
        "(%" in label
        or "in %" in label
        or "per cent" in label
        or "percent" in label
        or label.endswith("%")
        or re.search(r"\b(margin|growth|yield|roe|roce|roa)\b", label)
    ):
        return "NONE", "percent", "%"
    if "(times)" in label or "(x)" in label or re.search(r"\b(ratio|multiple)\b", label):
        return "NONE", "times", "×"
    if re.search(r"\b(in lakhs?|lakhs?)\b", label):
        return currency, "lakh", f"{symbol} lakh"
    if re.search(r"\b(in crores?|crores?)\b", label):
        return currency, "crore", f"{symbol} crore"
    return table_unit


def _apply_hand_checked_expectations(
    facts: list[FinancialFact],
    manifest: SourceManifest,
) -> list[FinancialFact]:
    if not manifest.hand_checked_expectations:
        return facts

    updated = list(facts)
    for exp in manifest.hand_checked_expectations:
        matched_idx: int | None = None
        for idx, fact in enumerate(updated):
            if fact.metric_key != exp.metric_key:
                continue
            if fact.period_label != exp.period_label:
                continue
            if exp.expected_page is not None and fact.locator.page != exp.expected_page:
                continue
            if exp.expected_table is not None and fact.locator.table != exp.expected_table:
                continue
            if (
                exp.expected_row_contains
                and exp.expected_row_contains.lower() not in fact.locator.row.lower()
            ):
                continue
            if (
                exp.expected_column_contains
                and exp.expected_column_contains.lower() not in fact.locator.column.lower()
            ):
                continue
            if fact.value_decimal != exp.expected_value_decimal:
                raise MalformedDocumentError(
                    f"Hand-checked value mismatch for {exp.metric_key} ({exp.period_label}): "
                    f"expected {exp.expected_value_decimal}, parsed {fact.value_decimal}"
                )
            if exp.expected_currency is not None and fact.currency != exp.expected_currency:
                raise MalformedDocumentError(
                    f"Hand-checked currency mismatch for {exp.metric_key} ({exp.period_label}): "
                    f"expected {exp.expected_currency}, parsed {fact.currency}"
                )
            if exp.expected_unit_scale is not None and fact.unit_scale != exp.expected_unit_scale:
                raise MalformedDocumentError(
                    f"Hand-checked unit mismatch for {exp.metric_key} ({exp.period_label}): "
                    f"expected {exp.expected_unit_scale}, parsed {fact.unit_scale}"
                )
            matched_idx = idx
            break

        if matched_idx is None:
            raise MalformedDocumentError(
                f"Hand-checked expectation not found in document bytes: "
                f"{exp.metric_key} ({exp.period_label})"
            )
        updated[matched_idx] = updated[matched_idx].model_copy(update={"is_hand_checked": True})
    return updated


def _extract_table_facts(
    *,
    rows: list[list[str]],
    page_number: int,
    table_index: int,
    table_title: str | None,
    section: str,
    unit_hint: str,
    manifest: SourceManifest,
) -> list[FinancialFact]:
    if len(rows) < 2:
        raise MalformedDocumentError(
            f"Table {table_index} on page {page_number} has fewer than 2 rows"
        )
    header = [re.sub(r"\s+", " ", cell).strip() for cell in rows[0]]
    if len(header) < 2:
        raise MalformedDocumentError(
            f"Table {table_index} on page {page_number} must have at least 2 columns"
        )

    unit_text = " ".join([unit_hint, table_title or "", header[0]])
    table_unit = _detect_unit(unit_text, manifest)

    col_periods: list[tuple[int, str, str, date | None, date]] = []
    for col_idx, col_label in enumerate(header[1:], start=1):
        if not col_label or col_label.lower() in {"note", "notes", "change", "yoy"}:
            continue
        p_label, p_start, p_end = _resolve_period(col_label, manifest)
        col_periods.append((col_idx, col_label, p_label, p_start, p_end))

    if not col_periods:
        raise MalformedDocumentError(
            f"Table {table_index} on page {page_number} has no identifiable period columns"
        )

    extracted: list[FinancialFact] = []
    cell_counts: dict[str, int] = {}
    for row in rows[1:]:
        padded = [re.sub(r"\s+", " ", c).strip() for c in row]
        if not padded or not padded[0]:
            continue
        row_label = padded[0]
        metric_key = _normalize_metric_key(row_label)
        currency, unit_scale, display_unit = _detect_row_unit(row_label, table_unit)
        for col_idx, col_label, p_label, p_start, p_end in col_periods:
            if col_idx >= len(padded):
                continue
            raw_cell = padded[col_idx]
            if not raw_cell or raw_cell.lower() in _IGNORED_DECORATOR_TOKENS:
                continue
            cell_currency, cell_scale, cell_display = currency, unit_scale, display_unit
            numeric_cell = raw_cell
            if raw_cell.endswith("%"):
                cell_currency, cell_scale, cell_display = "NONE", "percent", "%"
                numeric_cell = raw_cell[:-1]
            elif re.fullmatch(r"\([^)]+%\)", raw_cell):
                cell_currency, cell_scale, cell_display = "NONE", "percent", "%"
                numeric_cell = f"({raw_cell[1:-2].strip()})"
            val = _parse_decimal(numeric_cell)
            if val is None:
                raise MalformedDocumentError(
                    f"Unparseable numeric cell {raw_cell!r} at page {page_number}, "
                    f"table {table_index}, row {row_label!r}, column {col_label!r}"
                )
            base_cell_id = f"p{page_number}-t{table_index}-{_slugify(row_label)}-{_slugify(col_label)}"
            count = cell_counts.get(base_cell_id, 0) + 1
            cell_counts[base_cell_id] = count
            cell_id = base_cell_id if count == 1 else f"{base_cell_id}-{count}"
            excerpt = f"{row_label} | {col_label}: {raw_cell} ({cell_display})"
            extracted.append(
                FinancialFact(
                    fact_id=cell_id,
                    document_version_id="pending",
                    company_id=manifest.issuer.company_id,
                    metric_key=metric_key,
                    metric_label=row_label,
                    reporting_scope=manifest.reporting_scope,
                    period_label=p_label,
                    period_start=p_start,
                    period_end=p_end,
                    value_decimal=val,
                    currency=cell_currency,
                    unit_scale=cell_scale,
                    display_unit=cell_display,
                    locator=CellLocator(
                        page=page_number,
                        table=table_index,
                        table_title=table_title,
                        section=section,
                        row=row_label,
                        column=col_label,
                        cell_id=cell_id,
                        excerpt=excerpt,
                    ),
                    is_hand_checked=False,
                )
            )
    return extracted


def _repair_pdf_split_rows(rows: list[list[str]], page_text: str) -> list[list[str]]:
    """Join a displaced numeric cell only when the PDF text confirms one visual row.

    Some PDFs place a value just below its ruled cell. pdfplumber then emits a
    second, unlabelled row even though text extraction shows both values beside
    the labelled row. Avoid inferring joins from blank cells alone.
    """
    if not rows:
        return rows
    text_lines = [re.sub(r"\s+", " ", line).casefold() for line in page_text.splitlines()]
    repaired = [list(rows[0])]
    for row in rows[1:]:
        previous = repaired[-1]
        continuation = [cell.strip() for cell in row]
        if (
            len(continuation) == len(previous)
            and not continuation[0]
            and previous[0]
            and any(_parse_decimal(value) is not None for value in previous[1:] if value)
        ):
            additions = [
                (index, value)
                for index, value in enumerate(continuation[1:], start=1)
                if value
            ]
            if (
                additions
                and all(not previous[index] and _parse_decimal(value) is not None for index, value in additions)
                and any(
                    previous[0].casefold() in line
                    and all(value.casefold() in line for value in previous[1:] if value and _parse_decimal(value) is not None)
                    and all(value.casefold() in line for _, value in additions)
                    for line in text_lines
                )
            ):
                for index, value in additions:
                    previous[index] = value
                continue
        repaired.append(continuation)
    return repaired


def _parse_html(raw_bytes: bytes, manifest: SourceManifest) -> tuple[list[FinancialFact], list[PassageRecord]]:
    if b"\x00" in raw_bytes:
        raise MalformedDocumentError("HTML input contains null bytes")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MalformedDocumentError("HTML input is not valid UTF-8") from exc

    if not text.strip() or "<" not in text:
        raise MalformedDocumentError("HTML input is empty or lacks HTML markup")

    soup = BeautifulSoup(text, "html.parser")
    if soup.find("table") is None and not soup.get_text(strip=True):
        raise MalformedDocumentError("HTML document contains no readable text or tables")

    facts: list[FinancialFact] = []
    passages: list[PassageRecord] = []

    page_containers: list[Tag] = list(soup.select("[data-page]"))
    if not page_containers:
        fallback = soup.body if isinstance(soup.body, Tag) else soup
        page_containers = [fallback] if isinstance(fallback, Tag) else []

    global_table_idx = 0
    for default_page_num, container in enumerate(page_containers, start=1):
        page_attr = container.get("data-page") if isinstance(container, Tag) else None
        try:
            page_num = int(str(page_attr)) if page_attr is not None else default_page_num
        except ValueError as exc:
            raise MalformedDocumentError(f"Invalid data-page attribute: {page_attr!r}") from exc

        section_tag = container.find(["h1", "h2", "h3"])
        current_section = (
            re.sub(r"\s+", " ", section_tag.get_text(" ", strip=True)).strip()
            if section_tag
            else manifest.title
        )

        para_idx = 0
        for p_tag in container.find_all("p"):
            p_text = re.sub(r"\s+", " ", p_tag.get_text(" ", strip=True)).strip()
            if p_text:
                passages.append(
                    PassageRecord(
                        passage_id=f"p{page_num}-para{para_idx}",
                        document_version_id="pending",
                        company_id=manifest.issuer.company_id,
                        section=current_section,
                        page_number=page_num,
                        paragraph_index=para_idx,
                        text_content=p_text,
                    )
                )
                para_idx += 1

        for table_tag in container.find_all("table"):
            # RBI publication pages use tables for navigation and page layout. Without
            # an explicit financial-table marker, treating their cells as facts can
            # either reject a genuine publication or invent period/value pairs.
            # Keep the narrative passages, and require a separately validated
            # table extraction path for macro publications.
            if manifest.source_trust_tier == "official_macro" and table_tag.get("data-table") is None:
                continue
            global_table_idx += 1
            table_num_attr = table_tag.get("data-table")
            if table_num_attr is not None:
                try:
                    table_num = int(str(table_num_attr))
                except ValueError as exc:
                    raise MalformedDocumentError(
                        f"Invalid data-table attribute: {table_num_attr!r}"
                    ) from exc
            else:
                table_num = global_table_idx

            caption_tag = table_tag.find("caption")
            table_title = (
                re.sub(r"\s+", " ", caption_tag.get_text(" ", strip=True)).strip()
                if caption_tag
                else None
            )
            unit_hint = str(table_tag.get("data-unit") or "")

            rows: list[list[str]] = []
            thead = table_tag.find("thead")
            if isinstance(thead, Tag):
                head_trs = thead.find_all("tr")
                if len(head_trs) > 1:
                    grid: dict[tuple[int, int], str] = {}
                    max_col = 0
                    for r_idx, tr in enumerate(head_trs):
                        c_idx = 0
                        for cell in tr.find_all(["th", "td"]):
                            while (r_idx, c_idx) in grid:
                                c_idx += 1
                            txt = re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()
                            rowspan = _safe_span(cell.get("rowspan"))
                            colspan = _safe_span(cell.get("colspan"))
                            for dr in range(rowspan):
                                for dc in range(colspan):
                                    grid[(r_idx + dr, c_idx + dc)] = txt if dr == 0 else ""
                            c_idx += colspan
                            max_col = max(max_col, c_idx)
                    combined_header: list[str] = []
                    for col_i in range(max_col):
                        parts = [
                            grid.get((r_i, col_i), "")
                            for r_i in range(len(head_trs))
                            if grid.get((r_i, col_i), "")
                        ]
                        combined_header.append(" ".join(parts))
                    rows.append(combined_header)
                    for tr in table_tag.find_all("tr"):
                        if tr.parent is thead:
                            continue
                        cells = tr.find_all(["th", "td"])
                        if cells:
                            rows.append([c.get_text(" ", strip=True) for c in cells])
                else:
                    for tr in table_tag.find_all("tr"):
                        cells = tr.find_all(["th", "td"])
                        if cells:
                            rows.append([c.get_text(" ", strip=True) for c in cells])
            else:
                for tr in table_tag.find_all("tr"):
                    cells = tr.find_all(["th", "td"])
                    if cells:
                        rows.append([c.get_text(" ", strip=True) for c in cells])

            facts.extend(
                _extract_table_facts(
                    rows=rows,
                    page_number=page_num,
                    table_index=table_num,
                    table_title=table_title,
                    section=current_section,
                    unit_hint=unit_hint,
                    manifest=manifest,
                )
            )

    if not facts and not passages:
        raise MalformedDocumentError("No facts or passages could be extracted from HTML")

    return facts, passages


def _parse_pdf(raw_bytes: bytes, manifest: SourceManifest) -> tuple[list[FinancialFact], list[PassageRecord]]:
    if not raw_bytes.startswith(b"%PDF-"):
        raise MalformedDocumentError("File does not start with valid %PDF- header")

    facts: list[FinancialFact] = []
    passages: list[PassageRecord] = []
    try:
        with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
            if len(pdf.pages) == 0:
                raise MalformedDocumentError("PDF contains zero pages")
            if len(pdf.pages) > 500:
                raise MalformedDocumentError("PDF exceeds bounded 500-page ingestion limit")

            table_counter = 0
            for page_num, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                section = lines[0] if lines else manifest.title
                for para_idx, para in enumerate(
                    [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
                ):
                    passages.append(
                        PassageRecord(
                            passage_id=f"p{page_num}-para{para_idx}",
                            document_version_id="pending",
                            company_id=manifest.issuer.company_id,
                            section=section,
                            page_number=page_num,
                            paragraph_index=para_idx,
                            text_content=re.sub(r"\s+", " ", para),
                        )
                    )

                raw_tables = page.extract_tables() or []
                for raw_table in raw_tables:
                    cleaned_rows = [
                        [(cell or "").strip() for cell in row]
                        for row in raw_table
                        if row and any((cell or "").strip() for cell in row)
                    ]
                    if len(cleaned_rows) < 2:
                        continue
                    table_counter += 1
                    facts.extend(
                        _extract_table_facts(
                            rows=_repair_pdf_split_rows(cleaned_rows, text),
                            page_number=page_num,
                            table_index=table_counter,
                            table_title=None,
                            section=section,
                            unit_hint=text[:400],
                            manifest=manifest,
                        )
                    )
    except MalformedDocumentError:
        raise
    except Exception as exc:
        raise MalformedDocumentError(f"Failed to parse PDF document: {exc}") from exc

    if not facts and not passages:
        raise MalformedDocumentError("No readable text or tables found in PDF")
    return facts, passages


def _parse_json_filing(
    raw_bytes: bytes, manifest: SourceManifest
) -> tuple[list[FinancialFact], list[PassageRecord]]:
    try:
        payload: Any = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise MalformedDocumentError(f"Invalid JSON filing payload: {exc}") from exc

    if not isinstance(payload, dict):
        raise MalformedDocumentError("JSON filing must be an object")

    raw_facts = payload.get("facts", [])
    raw_passages = payload.get("passages", [])
    if not isinstance(raw_facts, list) or not isinstance(raw_passages, list):
        raise MalformedDocumentError("JSON filing 'facts' and 'passages' must be lists")

    facts: list[FinancialFact] = []
    for idx, item in enumerate(raw_facts):
        if not isinstance(item, dict):
            raise MalformedDocumentError(f"Fact at index {idx} must be an object")
        try:
            val = Decimal(str(item["value"]))
            if not val.is_finite():
                raise ValueError("Fact value must be finite")
            p_end = date.fromisoformat(str(item["period_end"]))
            p_start = date.fromisoformat(str(item["period_start"])) if item.get("period_start") else None
            loc = CellLocator.model_validate(item["locator"])
            facts.append(
                FinancialFact(
                    fact_id=loc.cell_id,
                    document_version_id="pending",
                    company_id=manifest.issuer.company_id,
                    metric_key=str(item["metric_key"]),
                    metric_label=str(item["metric_label"]),
                    reporting_scope=manifest.reporting_scope,
                    period_label=str(item["period_label"]),
                    period_start=p_start,
                    period_end=p_end,
                    value_decimal=val,
                    currency=str(item.get("currency", manifest.default_currency)),
                    unit_scale=str(item.get("unit_scale", manifest.default_unit_scale)),
                    display_unit=str(item.get("display_unit", manifest.default_display_unit)),
                    locator=loc,
                )
            )
        except Exception as exc:
            raise MalformedDocumentError(f"Malformed fact at index {idx}: {exc}") from exc

    passages: list[PassageRecord] = []
    for idx, item in enumerate(raw_passages):
        if not isinstance(item, dict):
            raise MalformedDocumentError(f"Passage at index {idx} must be an object")
        try:
            passages.append(
                PassageRecord(
                    passage_id=f"p{int(item['page_number'])}-para{idx}",
                    document_version_id="pending",
                    company_id=manifest.issuer.company_id,
                    section=str(item.get("section") or manifest.title),
                    page_number=int(item["page_number"]),
                    paragraph_index=int(item.get("paragraph_index", idx)),
                    text_content=str(item["text_content"]),
                )
            )
        except Exception as exc:
            raise MalformedDocumentError(f"Malformed passage at index {idx}: {exc}") from exc

    if not facts and not passages:
        raise MalformedDocumentError("JSON filing contains zero facts and zero passages")
    return facts, passages


def extract_document_contents(
    raw_bytes: bytes,
    media_type: MediaType,
    manifest: SourceManifest,
) -> tuple[list[FinancialFact], list[PassageRecord]]:
    """Extract facts and passages deterministically and validate hand-checked assertions."""
    if not raw_bytes:
        raise MalformedDocumentError("Document bytes are empty")

    if media_type == "text/html":
        facts, passages = _parse_html(raw_bytes, manifest)
    elif media_type == "application/pdf":
        facts, passages = _parse_pdf(raw_bytes, manifest)
    elif media_type == "application/json":
        facts, passages = _parse_json_filing(raw_bytes, manifest)
    else:
        raise MalformedDocumentError(f"Unsupported media type for structured extraction: {media_type}")

    verified_facts = _apply_hand_checked_expectations(facts, manifest)
    return verified_facts, passages
