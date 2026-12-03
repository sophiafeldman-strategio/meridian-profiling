"""Write the data quality report."""

from datetime import datetime
from pathlib import Path

DIMENSIONS = ("completeness", "consistency", "accuracy", "timeliness", "validity")


def _bad_row_client_id(bad_row) -> str:
    """The client id of one unreadable CSV row: its first field."""
    if isinstance(bad_row, list):
        return str(bad_row[0]).strip()
    return str(bad_row).split(",")[0].strip()


def _table_cell(text) -> str:
    """Text that is safe inside a markdown table cell."""
    return str(text).replace("|", "\\|")


def report(profiled: dict, findings: list, bad_rows: list, output_path: Path = Path("output/data_quality_report.md")) -> Path:
    """Write the formatted data quality report.

    The summary has rows read, unreadable rows, and the match rate.
    Unreadable rows are identified by client id.
    Each dimension has one table: a row per finding with a count, an example, and its impact.
    The last section is the three findings with the largest counts.

    Args:
        profiled: Summary, null table, and ranges from profile.
        findings: Profile findings plus validate findings.
        bad_rows: CSV rows Pandas could not parse.
        output_path: Where to write the markdown report.
    Returns:
        The path of the written file.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    match_rate = profiled["match_rate"]
    lines = [
        "# Meridian data quality report",
        "",
        f"Prepared: {datetime.now().strftime('%Y-%m-%d')}",
        "Prepared by: Sophia Feldman",
        "Prepared for: Meridian Capital Markets",
        "",
        "## Summary",
        "",
        "| | |",
        "| --- | ---: |",
        f"| Client rows read | {profiled['client_rows']} |",
        f"| Activity rows read | {profiled['activity_rows']} |",
        f"| Unreadable client rows | {len(bad_rows)} |",
        f"| Client rows with no activity | {profiled['clients_without_activity']} |",
        f"| Activity rows with no client | {profiled['activity_without_client']} |",
        f"| Match rate | {match_rate:.1%} |",
        "",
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

    for dimension in DIMENSIONS:
        lines.extend(["", f"## {dimension.title()}", ""])
        chosen = [finding for finding in findings if finding["dimension"] == dimension]
        if not chosen:
            lines.append("No findings.")
            continue
        lines.extend(["| Finding | Count | Example | Impact |", "| --- | ---: | --- | --- |"])
        for finding in chosen:
            lines.append(
                f"| {_table_cell(finding['title'])} | {finding['count']} "
                f"| `{_table_cell(finding['example'])}` | {_table_cell(finding['impact'])} |"
            )

    lines.append("")
    largest = sorted(findings, key=lambda finding: finding["count"], reverse=True)[:3]
    lines.extend(["## Top 3 recommendations", ""])
    if not largest:
        lines.append("No findings to act on.")
    for index, finding in enumerate(largest, start=1):
        lines.append(f"{index}. Fix **{finding['title']}** ({finding['count']}). {finding['impact']}")

    lines.append("")
    output_path.write_text("\n".join(lines))
    return output_path