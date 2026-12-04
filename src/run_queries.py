import sqlite3
from pathlib import Path

database_path = Path(__file__).resolve().parent.parent / "data" / "meridian.db"


queries = [
    "SELECT COUNT(*) As total_clients_with_rm FROM clients INNER JOIN relationship_managers ON relationship_managers.rm_id = clients.relationship_manager_id",
    "SELECT DISTINCT transactions.instrument_type FROM transactions",
    "SELECT COUNT(*) FROM transactions WHERE transactions.price IS NULL",
    "SELECT SUM(transactions.price * transactions.quantity) as TotalSum FROM transactions WHERE transactions.price IS NOT NULL",
]

def run_queries():
    conn = sqlite3.connect(database_path)
    cursor = conn.cursor()
    results = []
    for query in queries:
       cursor.execute(query)
       results.append(cursor.fetchall())
    return results

    conn.close()


def report_results(results):
    """ build a md report of the results """
    markdown_text = [
        '# Meridian Data Busines Questions Report',
        '',
        'Prepared by: Sophia Feldman',
        'Prepared for: Meridian Capital Markets',
        '',
        '| Question | Result |',
        '| --- | ---: |',
        f'| How many clients have a Relationship Manager? | {results[0][0][0]} |',
        f'| What are the different types of transactions? | {", ".join(row[0] for row in results[1])} |',
        f'| How many transactions have no price data point? | {results[2][0][0]} |',
        f'| What is the total sum of transactions with a price? | ${"{:,.2f}".format(results[3][0][0]) (results[3][0][0])} |',
    ]
    output_path = Path(__file__).resolve().parent.parent / "output" / "meridian_data_business_questions_report.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text('\n'.join(markdown_text))
    print(f"Report saved to {output_path}")

def main():
    results = run_queries()
    report_results(results)

if __name__ == "__main__":
    main()