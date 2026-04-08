#!/usr/bin/env python3
"""Query Yente for entity matches and display results with OpenSanctions links.

Usage:
    .venv/bin/python scripts/query_yente.py "Sberbank" RU
    .venv/bin/python scripts/query_yente.py "Huawei" CN
    .venv/bin/python scripts/query_yente.py "John Smith" US --schema Person
"""
import argparse
import asyncio

import httpx

from srmf.tools.models import YenteMatchInput
from srmf.tools.yente import YenteMatchTool


async def main() -> None:
    parser = argparse.ArgumentParser(description="Query Yente for entity matches")
    parser.add_argument("name", help="Entity name to search")
    parser.add_argument("country", help="ISO-2 country code (e.g. US, CN)")
    parser.add_argument("--schema", default="LegalEntity", choices=["LegalEntity", "Person"],
                        help="Entity schema (default: LegalEntity)")
    args = parser.parse_args()

    inp = YenteMatchInput(name=args.name, schema_=args.schema, country=args.country)

    async with httpx.AsyncClient() as client:
        tool = YenteMatchTool(client)
        result = await tool.run(inp)

    if not result.ok:
        print(f"ERROR: {result.error}")
        return

    data = result.data
    print(f"Query: {args.name}")
    print(data)
    if args.country:
        print(f"Country: {args.country}")
    print(f"Total matches: {data.total_matches}")
    print(f"Returned: {len(data.matches)} (after threshold filtering)")
    print()

    for i, m in enumerate(data.matches, 1):
        url = f"https://www.opensanctions.org/entities/{m.entity_id}/"
        print(f"  {i}. {m.name}")
        print(f"     Score: {m.score:.2f}")
        print(f"     Topics: {', '.join(m.topics) if m.topics else 'none'}")
        print(f"     Datasets: {len(m.datasets)} lists")
        print(f"     Link: {url}")
        print()


if __name__ == "__main__":
    asyncio.run(main())
