"""Write the data quality report."""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from profile import ACTIVITY_COLUMNS

DIMENSIONS = ("completeness", "consistency", "accuracy", "timeliness", "validity")


def _bad_row_client_id(bad_row) -> str:
    """The client id of one unreadable CSV row: its first field."""
    if isinstance(bad_row, list):
        return str(bad_row[0]).strip()
    return str(bad_row).split(",")[0].strip()


def _percent(count: int, total: int) -> str:
    """The count as a percent of the total, to one decimal place."""
    if not total:
        return "0.0%"
    share = (Decimal(count) / Decimal(total)) * Decimal(100)
    return f"{share.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


def _find_denominator(title: str, client_rows: int, activity_rows: int, client_lines: int) -> tuple[int, str]:
    """Finds the denominator. Picks what number the finding is divided by."""
    if title == "Client rows that could not be loaded":
        return client_lines, "client lines"
    activity_finding = (
        title.startswith("Activity")
        or "activity row" in title.lower()
        or any(column in title for column in ACTIVITY_COLUMNS)
    )
    if activity_finding:
        return activity_rows, "activity rows read"
    return client_rows, "client rows read"


def report(profiled: dict, findings: list, bad_rows: list, output_path: Path = Path("output/data_quality_report.md")) -> Path:
    """Write the formatted data quality report.

    The summary has rows read, unreadable rows, the share of each gap, and the match rate.
    Unreadable rows are identified by client id.
    Each dimension has one table: a row per finding with a count, its share, an example, and its impact.
    The last section is the three findings with the largest counts, plus conflicting client ids.

    Args:
        profiled: Summary, null table, and ranges from profile.
        findings: Profile findings plus validate findings.
        bad_rows: CSV rows Pandas could not parse.
        output_path: Where to write the markdown report.
    Returns:
        The path of the written file.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    client_rows = profiled["client_rows"]
    activity_rows = profiled["activity_rows"]
    unreadable = len(bad_rows)
    client_lines = client_rows + unreadable
    no_activity = profiled["clients_without_activity"]
    no_client = profiled["activity_without_client"]
    lines = [
        "# Meridian data quality report",
        "",
        f"Prepared: {datetime.now().strftime('%Y-%m-%d')}",
        "Prepared by: Sophia Feldman",
        "Prepared for: Meridian Capital Markets",
        "",
        "## Summary",
        "",
        "| | Count | Share |",
        "| --- | ---: | ---: |",
        f"| Client rows read | {client_rows} | |",
        f"| Activity rows read | {activity_rows} | |",
        f"| Unreadable client rows | {unreadable} | {_percent(unreadable, client_lines)} |",
        f"| Client rows with no activity | {no_activity} | {_percent(no_activity, client_rows)} |",
        f"| Activity rows with no client | {no_client} | {_percent(no_client, activity_rows)} |",
        f"| Match rate | | {profiled['match_rate']:.1%} |",
        "",
        f"Unreadable client rows are a share of all {client_lines} lines in the client file. "
        f"Client rows with no activity are a share of the {client_rows} client rows read. "
        f"Activity rows with no client are a share of the {activity_rows} activity rows read. "
        "Match rate is merged rows that have both a client and an activity record, "
        "divided by merged rows that have a client record.",
        "",
    ]
    if bad_rows:
        bad_row_ids = ", ".join(_bad_row_client_id(bad_row) for bad_row in bad_rows)
        lines.append(f"Unreadable rows (client_id): {bad_row_ids}")
    else:
        lines.append("Unreadable rows: none.")

    lines.extend(["", "### Blanks", "", "| Column | Expected blanks | Unexpected blanks |", "| --- | ---: | ---: |"])
    for row in profiled["nulls"]:
        lines.append(f"| {row['column']} | {row['expected']} | {row['unexpected']} |")

    lines.extend(["", "### Value ranges", "", "| Column | Minimum | Maximum |", "| --- | ---: | ---: |"])
    for row in profiled["ranges"]:
        lines.append(f"| {row['column']} | {row['minimum']} | {row['maximum']} |")

    lines.extend([
        "",
        f"In the tables below, share is the count divided by the {client_rows} client rows read. "
        f"A finding about activity uses the {activity_rows} activity rows read. "
        f"Rows that could not be loaded use all {client_lines} client lines.",
    ])

    for dimension in DIMENSIONS:
        lines.extend(["", f"## {dimension.title()}", ""])
        chosen = [finding for finding in findings if finding["dimension"] == dimension]
        if not chosen:
            lines.append("No findings.")
            continue
        lines.extend(["| Finding | Count | Share | Example | Impact |", "| --- | ---: | ---: | --- | --- |"])
        for finding in chosen:
            base, _base_name = _find_denominator(finding["title"], client_rows, activity_rows, client_lines)
            lines.append(
                f"| {finding['title']} | {finding['count']} | {_percent(finding['count'], base)} "
                f"| `{finding['example']}` | {finding['impact']} |"
            )

    lines.append("")
    largest = sorted(findings, key=lambda finding: finding["count"], reverse=True)[:3]
    conflict = next(
        (finding for finding in findings if finding["title"] == "BR-06 same client id on different client rows"),
        None,
    )
    if conflict is not None and conflict not in largest:
        largest.append(conflict)
    lines.extend(["## Recommendations", ""])
    if not largest:
        lines.append("No findings to act on.")
    for index, finding in enumerate(largest, start=1):
        base, base_name = _find_denominator(finding["title"], client_rows, activity_rows, client_lines)
        share = _percent(finding["count"], base)
        lines.append(
            f"{index}. Fix **{finding['title']}** ({finding['count']}, {share} of {base_name}). {finding['impact']}"
        )

    lines.append("")
    output_path.write_text("\n".join(lines))
    return output_path