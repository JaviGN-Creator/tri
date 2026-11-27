# TP-Link Retail Intelligence (TRI)

## Project overview

TRI is an internal retail intelligence platform designed to centralise, automate and analyse TP-Link's consumer retail operations in Spain. Initially designed for a single user, it must be scalable to support multiple users, markets and brands in the future.

## Business scope

- Market: Spain.
- Brands: TP-Link, Tapo and Mercusys.
- Business unit: Consumer / B2C.
- Main product divisions: Networking and Smart Home.

## Platform objectives

- Centralise the official product catalogue.
- Map products across retailers.
- Monitor retail prices, historical price changes, availability and stock.
- Monitor promotions and discounts.
- Audit retailer product pages and content.
- Monitor Where to Buy links.
- Analyse sales and marketing performance.
- Generate dashboards, reports and Excel exports.
- Identify retail opportunities and inconsistencies.

## Main retailers

Amazon Spain, MediaMarkt, PcComponentes, El Corte Inglés, Carrefour, FNAC, Worten and Alcampo. Support additional retailers without major architectural changes.

## Data acquisition strategy

1. Official APIs, when available.
2. Public structured data and website scraping.
3. Browser automation for dynamically rendered content.
4. Manual Excel and CSV imports.
5. Manual data entry.

Prioritise reliable and maintainable acquisition methods. The official TP-Link Spain catalogue (https://www.tp-link.com/es/) is the initial source for the Redes and Smart Home divisions. Discover categories and products dynamically; do not assume a fixed catalogue.

## Product Master

The Product Master is the central source of truth for product information. Support:

- Brand, model, product name, category and subcategory.
- Product variants and pack sizes.
- EAN and ASIN, when available.
- Official product URL and images.
- Product lifecycle status.
- Retailer-specific identifiers and purchase URLs.

A product may have multiple variants, categories and retailer listings. Link listings to the correct product or variant. Preserve multiple listings per retailer where applicable. Keep products without purchase links in the catalogue.

## Architecture principles

- Modular, scalable architecture and relational database with proper relationships, foreign keys and uniqueness constraints.
- Separate data acquisition, business logic and presentation.
- Reusable components and services; centralised configuration.
- Incremental updates, historical data preservation, deduplication and validation.
- Logging, error handling, retries, rate limiting and resumable ingestion.
- Secure credential management and automated testing.
- Reuse the existing project architecture and technology stack. Avoid unnecessary frameworks and dependencies.
- Excel files are import/export formats, not the primary database.

## Data quality rules

- Never invent product information, retailer URLs or identifiers.
- Missing information must remain null or be explicitly flagged.
- Extract actual Where to Buy links from the official website; never substitute guessed links or retailer search results.
- Preserve original source URLs and tracking parameters; store cleaned and resolved destination URLs separately.
- Distinguish direct product links from generic retailer links.
- Record data sources and extraction timestamps.
- Distinguish verified, unverified, missing and failed data. An extraction failure is not evidence that no retailer listing exists.
- Preserve historical records when information changes.
- Respect website access policies and rate limits. Never bypass authentication, CAPTCHAs or access restrictions.
- Do not expose credentials in source code, logs or exports. Use environment variables or an appropriate secret store.

## Development workflow

Before implementing a new module:

1. Inspect the existing repository and database.
2. Identify reusable components.
3. Explain the proposed implementation, dependencies and potential risks.
4. Implement the module.
5. Test it using real data where permitted.
6. Execute and validate the results.
7. Document the implementation and unresolved limitations.

Do not modify unrelated functionality or introduce breaking changes without approval. Ask for approval before major architectural changes, destructive database migrations or adding paid services. Do not claim completion unless acceptance criteria have been validated. Report failures explicitly.

## Current MVP priorities

1. Product Master database.
2. Official product catalogue extraction.
3. Where to Buy retailer mapping.
4. Retailer product identification.
5. Price and availability monitoring.
6. Basic dashboards and Excel exports.

Prioritise functional, accurate and reliable data acquisition before advanced analytics or visual improvements. These priorities describe the roadmap, not an instruction to implement every module at once. Follow the scope of the current task.
