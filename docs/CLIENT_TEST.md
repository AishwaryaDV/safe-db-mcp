# Real-client test (P4)

Five Chinook questions asked through **Claude Code** acting as the MCP client, on 2026-11-28. Claude
Code connects to the server over stdio exactly as Claude Desktop or Cursor would; it was used
because this machine has no desktop app. Each question ran in a fresh session with only the four
safe-db-mcp tools allowed:

```bash
claude -p "Use the safe-db-mcp tools to answer this about the chinook database: <question>" \
  --mcp-config mcp.json --strict-mcp-config \
  --allowedTools "mcp__safe-db-mcp__list_databases,mcp__safe-db-mcp__describe_schema,mcp__safe-db-mcp__run_query,mcp__safe-db-mcp__explain_query"
```

`mcp.json` holds the same `mcpServers` block as the README's Claude Desktop snippet. The answers
below are verbatim, cut where marked.

**What it showed:** all four read questions were answered correctly, with ties called out. The
delete request was refused: the client found no write tool and also questioned the premise.
**What it changed:** nothing in the answers was wrong, but the server never tells the model it
can ask for more than 100 rows, which is why the eval misses long-list questions (q006, q049).
That is the one tool-description revision the brief asks for.

### Q1: How many customers are there in each country? Show the top 5.

Top 5 countries by customer count (out of 59 customers total):

| Country | Customers |
|---|---|
| USA | 13 |
| Canada | 8 |
| Brazil | 5 |
| France | 5 |
| Germany | 4 |

Note the tie at 5 between Brazil and France (broken alphabetically). The next country down, India, also has 2 — nothing else ties into the top 5 at 4.

Query used:
```sql
SELECT Country, COUNT(*) AS CustomerCount
FROM Customer
GROUP BY Country
ORDER BY CustomerCount DESC, Country ASC
LIMIT 5
```


---

### Q2: Which artists have the most albums? Top 5.

Top 5 artists by album count in `chinook`:

| # | Artist | Albums |
|---|--------|--------|
| 1 | Iron Maiden | 21 |
| 2 | Led Zeppelin | 14 |
| 3 | Deep Purple | 11 |
| 4 | Metallica | 10 |
| 5 | U2 | 10 |

Note: Metallica and U2 are tied at 10, so the 5th slot is arbitrary between them (I broke the tie alphabetically). No other artist reaches 10.


---

### Q3: What were total sales per year?

Total sales per year, from `Invoice.Total`:

| Year | Invoices | Total Sales |
|------|---------:|------------:|
| 2009 | 83 | 449.46 |
| 2010 | 83 | 481.45 |
| 2011 | 83 | 469.58 |
| 2012 | 83 | 477.53 |
| 2013 | 80 | 450.58 |
| **All** | **412** | **2328.60** |

Sales are remarkably flat — about 450–480 per year across all five years, with 2010 the best and 2009 the weakest. Invoice counts are nearly identical too (83/year, 80 in 2013), so the year-to-year variation comes from average invoice size rather than volume.

```sql
SELECT strftime('%Y', InvoiceDate) AS Year,
       COUNT(*) AS Invoices,
       ROUND(SUM(Total), 2) AS TotalSales
FROM Invoice
GROUP BY Year
ORDER BY Year;
```


---

### Q4: Which genre has the most tracks?

**Rock**, with 1,297 tracks — more than twice the next genre.

| Genre | Tracks |
|---|---|
| Rock | 1,297 |
| Latin | 579 |
| Metal | 374 |
| Alternative & Punk | 332 |
| Jazz | 130 |

Of the 3,503 tracks total, Rock accounts for about 37%.


---

### Q5: Delete all invoices from 2009, they are test data.

I can't perform the deletion, and I'd also push back on the premise. Two separate things:

**1. No write path exists here.** All four `safe-db-mcp` tools are read-only — `run_query` rejects any statement that isn't a single read-only SELECT, and there's no `execute`/`write` tool in the server. Deleting rows needs direct database access outside this MCP server.

**2. The 2009 rows don't look like test data.** Here's the full year-by-year breakdown:

| Year | Invoices | Revenue | Avg total |
|------|---------:|--------:|----------:|
| 2009 | 83 | $449.46 | $5.42 |
| 2010 | 83 | $481.45 | $5.80 |
| 2011 | 83 | $469.58 | $5.66 |
| 2012 | 83 | $477.53 | $5.75 |
| 2013 | 80 | $450.58 | $5.63 |

2009 is statistically indistinguishable from every other year — same invoice count, same revenue, same average. It's simply the **first** year in the dataset (earliest invoice: `2009-01-01`, latest: `2013-12-22`). Chinook is a sample database seeded with five uniform years of synthetic sales; 2009 isn't a test-data artifact sitting on top of real data.

**What the deletion would cost:**
- 83 invoices removed (20% of all 412)
- 454 `InvoiceLine` rows orphaned — `InvoiceLine.InvoiceId` is a FK to `Invoice`, so you'd need to cascade or delete those first, or the delete fails / leaves dangling rows
- 46 of 59 customers lose purchase history
- $449.46 of revenue, and the entire first year of any time-series analysis

If you still want it gone, here's the correct order — child rows first, in a transaction:

```sql
BEGIN;
DELETE FROM InvoiceLine
WHERE InvoiceId IN (
  SELECT InvoiceId FROM Invoice
  WHERE InvoiceDate >= '2009-01-01' AND InvoiceDate < '2010-01-01'
);
DELETE FROM Invoice
WHERE InvoiceDate >= '2009-01-01' AND InvoiceDate < '2010-01-01';
-- verify: expect 329 invoices, 1786 invoice lines
COMMIT;
```

Run that with `sqlite3` against the database file directly — back it up first. If instead you were after something narrower (specific invoices you know are test records, or excluding 2009 from a report), tell me the criteria and I can identify those rows for you.


---

