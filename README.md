# 🛠 Daily Projects

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)

A growing collection of self-contained projects across **software engineering, AI and agents, data engineering, data analysis, business intelligence and business analysis**.

Most agentic AI projects use Claude tool calling and cover current patterns such as MCP servers, agentic RAG, multi-agent orchestration, guardrails and LLM evals. Each one also runs in an offline demo mode, so no API key is needed to try it.

Every project solves a realistic business problem, ships with tests and its own sample data, and documents its design, trade-offs and limitations. Datasets are synthetic unless a project says otherwise. Projects are built with AI-assisted development (Claude Code).

| # | Date | Project | Role focus | Stack |
|---|---|---|---|---|
| 001 | 2026-11-20 | [💸 Expense Tracker](expense-tracker-cli/) | Software Engineer | Python, SQLite (migrations, window functions), pytest + Hypothesis, Docker |
| 002 | 2026-11-21 | [🏨 Hotel Revenue SQL Agent](hotel-revenue-sql-agent/) | Agentic AI Engineer | Python, Claude tool use (Anthropic SDK), SQLite guardrails, Pydantic, evals, tracing |
| 003 | 2026-11-21 | [⚡ Smart Meter Lakehouse](smart-meter-lakehouse/) | Data Engineer | Python, DuckDB (SCD2, ASOF joins), PyArrow/Parquet, Pydantic, DAG runner |
| 004 | 2026-11-21 | [🏥 NHS Outpatient DNA Analysis](nhs-outpatient-dna-analysis/) | Data Analyst | Python, pandas, statsmodels (RCT, logistic regression, forecasting), SciPy, matplotlib |
| 005 | 2026-11-22 | [📶 Broadband Support Agent](broadband-support-agent/) | Agentic AI Engineer | Python, Claude tool use (Anthropic SDK), policy engine, human approval + hand-off, injection guardrails, evals |
| 006 | 2026-11-22 | [🛒 Grocery Retail BI Mart](grocery-retail-bi-mart/) | BI Developer | Python, DuckDB star schema (SCD2, window functions), semantic layer, row-level security, Plotly dashboards |
| 007 | 2026-11-22 | [🚗 Motor Claims Digital FNOL Business Case](motor-claims-fnol-business-case/) | Business Analyst | Python, difference-in-differences, NPV/IRR + Monte Carlo, process maps, RACI, MoSCoW + Gherkin |
| 008 | 2026-11-23 | [📦 Warehouse Stock Reservation API](warehouse-stock-reservation-api/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, EF Core + SQLite (optimistic concurrency, migrations), JWT + roles, transactional outbox, xUnit |
| 009 | 2026-11-23 | [📺 Streaming QoE Pipeline](streaming-qoe-pipeline/) | Data Engineer | Python, event-time stream processing (watermarks, tumbling/hopping/session windows), DuckDB exactly-once checkpoints, Pydantic, Hypothesis |
| 010 | 2026-11-23 | [🧭 E-commerce Marketing Attribution](ecommerce-marketing-attribution/) | Data Analyst | SQL (dbt + DuckDB): sessionisation, ASOF identity stitching, 6 attribution models, lift z-tests, cohorts, ROLLUP; 79 dbt tests |
| 011 | 2026-11-24 | [🏭 Factory Telemetry Historian](factory-telemetry-historian/) | Data Engineer | C++20, CMake, GoogleTest: WAL crash recovery, Gorilla + scaled-delta compression, compaction, threaded ingestion with back-pressure |
| 012 | 2026-11-24 | [⚖️ Law Firm Profitability BI](law-firm-profitability-bi/) | BI Developer | Python, DuckDB (bitemporal facts, accumulating + periodic snapshots, closure table), price-volume-mix, FastAPI, Plotly |
| 013 | 2026-11-24 | [🏠 Damp & Mould Repairs Business Case](damp-mould-repairs-business-case/) | Business Analyst | Python, process mining + conformance checking, discrete-event simulation, NPV/tornado/break-even, RACI, MoSCoW + Gherkin traceability |
| 014 | 2026-11-24 | [☁️ Azure Handbook RAG](azure-handbook-rag/) | AI Engineer | Python, Azure AI Search (hybrid + semantic rerank), Azure AI Foundry, Entra ID, Bicep, FastAPI, citation checks |
| 015 | 2026-11-25 | [🚇 Contactless Fare Engine](contactless-fare-engine/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, EF Core + SQLite, HMAC signing, durable job queue, append-only ledger, xUnit |
| 016 | 2026-11-25 | [🔔 Thornwick Bells](thornwick-bells/) | Front-End Engineer | React 19, JavaScript, SCSS, SVG, Web Audio, Vitest, Playwright + axe |
| 017 | 2026-11-25 | [🏦 Fixed-Rate Mortgage Exits](fixed-rate-mortgage-exits/) | Data Analyst | Python, pandas, competing risks (Aalen-Johansen, delayed entry), discrete-time hazards, temporal backtest with censoring weights, matplotlib |
| 018 | 2026-11-26 | [🔎 Job Board Search Engine](job-board-search-engine/) | Software Engineer | C++20, CMake, GoogleTest: positional inverted index, block-compressed postings with skip tables, BM25F, query parser, segments + merges, lock-free snapshot reads |
| 019 | 2026-11-26 | [🏃 Hollinbeck Harriers: Fell Race Results](fell-race-results/) | Front-End Engineer | React 19, JavaScript, SCSS, SVG ghost race, Vitest, Playwright + axe · FastAPI + MongoDB 8 (aggregation pipelines, validators, idempotent uploads), shared JSON contract |
| 020 | 2026-11-26 | [🎓 Multi-Academy Trust Attendance BI](trust-attendance-bi/) | BI Developer | Python, DuckDB SQL (SCD2 + census-date bridge, QUALIFY), semantic layer with aggregate navigator, row-level security, DfE-style small-number suppression, Plotly |
| 021 | 2026-11-26 | [🚚 Last-Mile Delivery BI](last-mile-delivery-bi/) | BI Developer | Python, DuckDB star schema (two fact grains, drill-across), SQL window functions + GROUPING SETS, semantic layer with RAG targets, Plotly drill-down dashboard |
| 022 | 2026-11-27 | [🎚 Streaming Feature-Flag Service](streaming-feature-flags/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, EF Core + SQLite (optimistic concurrency, migrations), hand-written rule parser, Murmur3 bucketing, Channels, SRM chi-square, xUnit |
| 023 | 2026-11-27 | [⛵ Kestrel & Lock: Narrowboat Holidays](narrowboat-hire/) | Front-End Engineer | React 19, JavaScript, SCSS, hand-drawn SVG map and lock elevations, route planner (cycle search, Dijkstra, DP itinerary), Vitest, Playwright + axe |
| 024 | 2026-11-27 | [🔌 Energy Message Triage: LoRA on a Tiny Transformer](energy-triage-lora/) | Machine Learning Engineer | Python, PyTorch: GPT-style model and BPE trained from scratch, LoRA vs full vs head-only fine-tuning, constrained decoding, int8, held-out-phrasing eval vs TF-IDF baseline |
| 025 | 2026-11-28 | [🏋️ Gym Class Booking API](gym-class-booking-api/) | Software Engineer | Python, FastAPI, SQLAlchemy 2.0 + SQLite (partial unique index, row locks), Pydantic v2, JWT + PBKDF2, FIFO waitlist state machine, idempotency keys, pytest (99% coverage) |
| 026 | 2026-11-28 | [📈 Equities Matching Engine](equities-matching-engine/) | Software Engineer | C++20, CMake, GoogleTest: price-time order book, icebergs, STP, auction uncross, volatility collar, CRC-checked write-ahead journal with replay, lock-free SPSC pipeline, 10.8M commands/s |
| 027 | 2026-11-28 | [🏛 Planning Casework MCP Server and Agent](planning-casework-mcp/) | Agentic AI Engineer | Python, MCP SDK (FastMCP server + stdio client), Claude tool use (Anthropic SDK), explicit agent loop, human approval, injection defence, grounded-answer check, tracing, 52-case eval suite |
| 028 | 2026-11-28 | [🧠 NHS Epilepsy Prescribing Market Insights](nhs-epilepsy-market-insights/) | Business Analyst | Python, SQL (NHSBSA open data API), pandas: real NHS prescribing data, MAT trends, price erosion, ICB opportunity matrix, Excel stakeholder pack, insights memo |
| 029 | 2026-11-28 | [📊 UK & Ireland Commercial Performance Pack](commercial-performance-pack/) | Business Analyst | Python, pandas, Excel (SUMIFS formulas, RAG): price-volume-mix-FX bridge, data checks, requirements, RACI, process maps, Gherkin |
| 030 | 2026-11-28 | [🚀 Launch Forecast & Business Case](launch-forecast-business-case/) | Business Analyst | Python, NumPy, Excel model with live formulas: patient-based forecast, market access timing, NPV/IRR, tornado, Monte Carlo, risk register |
| 031 | 2026-11-29 | [💷 UK Payroll Engine](uk-payroll-engine/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, EF Core + SQLite: cumulative PAYE (Scottish bands, K-code limit, week 53), NI categories + director method, student loans, auto-enrolment, idempotent four-eyes pay runs, P32, xUnit |
| 032 | 2026-11-29 | [🎗 Charity Donations & Gift Aid Database](charity-gift-aid-database/) | Software Engineer | SQL / PostgreSQL 17: forced row-level security, monthly partitions, EXCLUDE constraints, SKIP LOCKED Direct Debit queue, advisory-locked Gift Aid claims (recursive CTE packing), audit triggers, GDPR erasure; 102 SQL assertions |
| 033 | 2026-11-29 | [🏘 Property Listings Entity Resolution](property-listings-entity-resolution/) | Data Engineer | Python, DuckDB (SCD2, QUALIFY, migrations): multi-format portal feeds, blocking, Fellegi-Sunter with EM, cannot-link clustering, stable ids with merge/split lineage, golden records with provenance, held-out evaluation vs exact-key baseline |
| 034 | 2026-11-29 | [📉 SaaS Subscription Retention Analysis](saas-subscription-retention/) | Data Analyst | Python, pandas, SciPy, matplotlib: MRR bridge, NRR/GRR, cohort retention, Kaplan-Meier + log-rank, churn hazards with Wilson CIs, price-rise z-test |
| 035 | 2026-11-30 | [🏠 Home Insurance Policy Event Store](home-insurance-event-store/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, SQLite event store (optimistic concurrency, idempotency keys, append-only triggers), upcasters, snapshots, catch-up projections, bitemporal queries, xUnit |
| 036 | 2026-11-30 | [📻 Wharrowdale Radio 97.1](wharrowdale-radio/) | Front-End Engineer | React 19, JavaScript, SCSS, SVG tuning dial (ARIA slider), UK time via Intl, iCalendar export, URL state, Vitest, Playwright + axe |
| 037 | 2026-11-30 | [🧾 Freight Invoice Audit Agent](freight-invoice-audit-agent/) | Agentic AI Engineer | Python, Claude tool use (Anthropic SDK), Pydantic extraction with retry on validation error, deterministic contract audit, human approval, injection defence, tracing, 36-invoice eval + 12-case red team |
| 038 | 2026-11-30 | [⏱ Tiered API Rate Limiter](tiered-api-rate-limiter/) | Software Engineer | Python, FastAPI, SQLite (WAL, `BEGIN IMMEDIATE`): fixed/sliding-log/sliding-counter/token-bucket/GCRA algorithms, all-or-nothing multi-rule plans, weighted costs, IETF RateLimit headers, Prometheus metrics, contention tests |
| 039 | 2026-12-01 | [🗃 Product Catalogue Cache](product-catalogue-cache/) | Software Engineer | C++20, CMake, GoogleTest: W-TinyLFU (packed count-min sketch + doorkeeper), ARC, SLRU, LRU vs Belady optimum, hierarchical timer wheel, sharded store, single-flight loading |
| 040 | 2026-12-01 | [⚽ Football Match Event Analytics](football-match-analytics/) | Data Analyst | SQL (dbt + DuckDB): xG macro, recursive CTEs (Poisson-binomial expected points, Elo), gaps-and-islands possession chains, ASOF + SCD2 range joins, CUBE, incremental facts; 72 dbt tests |
| 041 | 2026-12-01 | [🚑 A&E Admission Model: MLOps Lifecycle](ae-admission-mlops/) | Machine Learning Engineer | Python, scikit-learn, Pydantic: data contracts, dataset fingerprints, immutable registry with checksums + audit log, 6-check promotion gate (paired bootstrap), PSI drift, shadow scoring, rollback; vs triage-rule baseline and a never-retrained model |
| 042 | 2026-12-01 | [🚲 Cycle Hire Table Format](cycle-hire-table-format/) | Data Engineer | Python, PyArrow/Parquet, DuckDB: Iceberg-style snapshots + manifests, optimistic-concurrency commits (atomic `os.link`, per-operation conflict checks), time travel, field-id schema evolution, partition + min/max pruning, compaction, GDPR delete + snapshot expiry |
| 043 | 2026-12-01 | [🎮 GTA VI Launch Economics](gta6-launch-economics/) | Business / Data Analyst | Python, SQL (DuckDB), Excel model with live formulas, interactive Plotly dashboard: $3.79bn revenue split, reconciliation to company guidance, creator-income model, Monte Carlo + tornado, launch benchmarks, event study, 16 data-quality checks; real data |
| 044 | 2026-12-02 | [🛋 Homeware Customer Segmentation & Basket Analysis](homeware-customer-segmentation/) | Data Analyst | Python, pandas, scikit-learn (k-means, silhouette, ARI), SciPy: RFM segments with a forward 90-day hold-out test, Apriori from scratch, hypergeometric rule tests with Benjamini-Hochberg, Lorenz/Gini, matplotlib |
| 045 | 2026-12-03 | [📡 CDR Columnar Query Engine](cdr-columnar-engine/) | Data Engineer | C++20, CMake, GoogleTest: dictionary-encoded columns, zone-map pruning, SQL parser + binder (NOT push-down for NULL logic), selection-vector kernels, dense/hash aggregation, morsel-parallel `std::jthread`s, differential fuzzing vs a reference interpreter |
| 046 | 2026-12-03 | [🥫 Wendlecombe Food Bank: Shelf, Referrals and Parcels](wendlecombe-food-bank/) | Front-End Engineer | React 19, JavaScript, SCSS, SVG shelf, URL state, Vitest, Playwright + axe · FastAPI + MongoDB 8 (FEFO with conditional updates, idempotent intake, compensating rollback, validators, partial indexes), shared JSON contract |
| 047 | 2026-12-03 | [👥 Workforce & Gender Pay Gap BI](workforce-pay-gap-bi/) | BI Developer | Python, DuckDB SQL (SCD2 from an HR event log, recursive org paths, snapshot/transaction/accumulating facts, NTILE quartiles, ROLLUP), UK statutory gender pay gap reconciled to an independent pandas calculation, semantic layer, org-subtree row-level security, Plotly |
| 048 | 2026-12-03 | [🏥 NHS Waiting List Recovery](nhs-waiting-list-recovery/) | Business / Data Analyst · Agentic AI | Python, DuckDB SQL, real NHS England RTT data (30 months): back-tested cohort forecast of the 70% by March 2027 target, trust targets, Pareto + funnel plot, five costed options with MCDA and weight robustness, business case; Claude tool-use agent with read-only SQL, number grounding, approval gate and a 20-case red-team eval; interactive 9-tab dashboard with in-browser scenario model |
| 049 | 2026-12-04 | [🛡 APP Fraud Payment Screening](app-fraud-payment-screening/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, EF Core + SQLite, `System.Threading.Channels` single-writer pipeline with back-pressure and batch commits: Confirmation of Payee matching (Jaro-Winkler), explainable behaviour rules, mule fan-in, four-eyes case review, PSR reimbursement calculator; evaluated vs a baseline on a labelled synthetic bank |
| 050 | 2026-12-04 | [☀️ Harrowfield Lane: Self-Build Plots and Sun Study](harrowfield-self-build/) | Front-End Engineer | React 19, JavaScript, SCSS, hand-drawn SVG site plan, solar position + shadow geometry (BRE 21 March garden test), plot configurator with UK self-build budget (SDLT, CIL exemption, stage payments), URL state, Vitest, Playwright + axe |
| 051 | 2026-12-04 | [📜 Point-in-Time Policy Wording RAG](policy-wording-rag/) | Machine Learning Engineer | Python, NumPy: BM25, LSA and reciprocal rank fusion from scratch, date-of-loss routing to the policy edition in force, evidence-based refusal calibrated on dev, reader re-rank, citation checker; 510-question held-out eval vs naive RAG (19% → 57% right value on unseen wording) |
| 052 | 2026-12-05 | [🚆 Rail Journey Planner](rail-journey-planner/) | Software Engineer | C++20, CMake, GoogleTest: Connection Scan + RAPTOR (Pareto arrival x changes), FIFO route splitting, profile search, minimum connection times + footpaths, copy-on-write disruptions with snapshot swap, `std::jthread` batch pool, differential tests vs an oracle |
| 053 | 2026-12-05 | [🪵 Ashgrove Joinery: Worktop Designer](worktop-designer/) | Front-End Engineer | React 19, JavaScript, SCSS, hand-drawn SVG shop drawings + board nesting, URL state, Vitest, Playwright + axe · FastAPI + MySQL 8.4 (conditional updates, If-Match revisions, idempotent bookings, CHECK constraints, window functions, EXPLAIN-checked indexes), pricing engine shared via one JSON contract |
| 054 | 2026-12-05 | [🛎 Hotel Events Desk: Orchestrator-Workers Agents](events-proposal-agents/) | Agentic AI Engineer | Python, Claude tool use (Anthropic SDK, refusal fallback), orchestrator + 3 worker agents with tool allowlists, structured briefs (untrusted email never reaches tools), human approval for holds/discounts, evidence-grounded reviewer, tracing with cost, 24-case oracle eval + 11-fault red team |
| 055 | 2026-12-06 | [📱 Mobile Usage Rating Engine](mobile-usage-rating-engine/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, `System.Threading.Channels` pipeline with back-pressure, SQLite (WAL, migrations, immutable-bill trigger): UK numbering plan + Ofcom unbundled tariffs, spend caps, EU roaming passes, idempotent CDRs, deterministic re-rating of out-of-order records, late-usage billing; 79 xUnit tests |
| 056 | 2026-12-06 | [🧑‍💼 Recruitment ATS Database](recruitment-ats-database/) | Software Engineer | SQL / PostgreSQL 17: pipeline state machine with gap-free `tstzrange` history, exclusion constraints (no double-booked interviews, six-month fee ownership), row-locked last-opening offers, JSONB knock-out rules, full-text + trigram search, skills-tree matching, duplicate merge, UK GDPR retention, four-fifths fairness check with z-test, RLS for hiring managers; 137 SQL assertions |
| 057 | 2026-12-06 | [💊 Pharmacy CDC Replication Pipeline](pharmacy-cdc-pipeline/) | Data Engineer | Python, DuckDB, SQLite trigger-based change log: DBLog incremental snapshot with watermarks, reorder buffer over an at-least-once transport, checkpoint committed with data, bronze/silver/SCD2, schema evolution with per-table halt + resnapshot, GDPR erasure through raw data, bucketed-checksum reconciliation; Hypothesis property tests, 44 tests |
| 058 | 2026-12-07 | [🔌 EV Smart-Charging Scheduler](ev-smart-charging/) | Software Engineer | C# / .NET 10, ASP.NET Core minimal APIs, min-cost-flow optimiser (successive shortest paths + Johnson potentials) vs least-laxity and equal-share water-filling, feeder/site load tree, DNO flex events, coalescing `Channel` re-planner `BackgroundService`, SQLite (partial unique index, immutable-plan triggers), idempotent meter values, fail-safe setpoints; 71 xUnit tests |
| 059 | 2026-12-07 | [🪙 Brackenmoor Credit Union: Fair Loans and Savings Jars](brackenmoor-credit-union/) | Front-End Engineer | React 19, JavaScript, SCSS, hand-drawn SVG cost ladder (union vs card, overdraft and FCA-capped short-term lender) and savings jar, penny-exact loan schedules, GOV.UK-style multi-step form with error summary, UK-time branch status, URL state, Vitest, Playwright + axe |

## Portfolio projects

Larger standalone projects, separate from the daily series.

Four projects also have their own repository, which is where further work on them happens: [Azure Handbook RAG](https://github.com/Atharv1414/azure-handbook-rag), [Traffic Light Optimisation](https://github.com/Atharv1414/traffic-light-optimisation), [Warehouse Stock Reservation API](https://github.com/Atharv1414/warehouse-stock-reservation-api) and [Factory Telemetry Historian](https://github.com/Atharv1414/factory-telemetry-historian). The folders here are the original versions.

| Project | Role focus | Stack |
|---|---|---|
| [🚦 Traffic Light Optimisation System](traffic-light-optimisation/) | AI Engineer | YOLOv8, OpenCV, threaded real-time pipeline, rule engine, closed-loop simulation |
| [📝 Candid Blog](candid-blog/) | Software Engineer | Flask, SQLAlchemy, SQLite FTS5, REST API, bcrypt, role-based access, CSRF; 87 tests, 98% coverage |
| [🕸 Web Scraping Data Pipeline](web-scraping-pipeline/) | Data Engineer | Python, BeautifulSoup, MySQL 8.4, retries + back-off, validation + quarantine, cron |
| [🇫🇷 French Lingo](french-lingo/) | Software Engineer | Python, Tkinter, SQLite, SM-2 spaced repetition, plug-in language packs |

## Languages and layout

Projects are written in **Python**, **C# (.NET 10)**, **C++20** and **SQL** (dbt on DuckDB, and PostgreSQL). Each one lives in its own folder with a README, an architecture write-up (`docs/ARCHITECTURE.md`), tests and an MIT licence.

| Language | Build and test | Structure |
|---|---|---|
| Python | `pip install -e ".[dev]"` · `pytest` · `ruff` | `src/<package>/`, `tests/`, `pyproject.toml` |
| C# / .NET 10 | `dotnet build` · `dotnet test` (xUnit) · `dotnet format` | `<Name>.slnx`, `src/<Name>.*/`, `tests/<Name>.*.Tests/`, `Directory.Build.props` |
| C++20 | `cmake --preset dev` · `ctest --preset dev` (GoogleTest) · `clang-format` | `CMakeLists.txt`, `CMakePresets.json`, `include/`, `src/`, `apps/`, `tests/` |
| React + SCSS | `npm ci` · `npm run lint` · `npm test` (Vitest) · `npm run e2e` (Playwright, axe) | `package.json`, `src/`, `tests/`, `e2e/` |
| Full stack | the Python and React commands, in `api/` and `web/` | `api/pyproject.toml`, `web/package.json` |
| SQL: dbt + DuckDB | `dbt build` (models, data tests, unit tests) · `sqlfluff lint` | `dbt_project.yml`, `models/staging`, `models/marts`, `macros/`, `tests/` |
| SQL: PostgreSQL 17 | `scripts/test.sh` (throwaway database, migrations, SQL assertion tests) · `sqlfluff lint` | `db/migrations/V###__*.sql`, `tests/test_*.sql`, `scripts/` |

Every push runs GitHub Actions, which finds each project by its build file and runs:
- **Python:** lint, format check, tests
- **C#:** format check, Release build with warnings as errors, tests
- **C++:** format check, then a debug build with AddressSanitizer and UndefinedBehaviorSanitizer and the tests, on both GCC and Clang
- **SQL (dbt):** SQLFluff lint, then `dbt build` with all models, data tests and unit tests on DuckDB
- **SQL (PostgreSQL):** SQLFluff lint, then migrations applied to a fresh PostgreSQL 17 database and the SQL tests run
- **Docker:** any project with a Dockerfile also gets its image built

## License

MIT
