# USD Exchange Rate

This skill provides the current exchange rate for the US Dollar (USD) to Brazilian Real (BRL).

## Description
Fetches the latest USD/BRL rates, prioritizing data from `dolarhoje.com` and `wise.com`.

## Procedure
1. Use the `web_search_tool` to find current USD values on `dolarhoje.com`.
2. Use the `web_search_tool` to find current conversion rates on `wise.com`.
3. Compare results from both sources if available.
4. Present the most recent and accurate quote to the user, noting the source.

## Search Queries
- "cotação dólar hoje dolarhoje.com"
- "USD to BRL exchange rate wise.com"
