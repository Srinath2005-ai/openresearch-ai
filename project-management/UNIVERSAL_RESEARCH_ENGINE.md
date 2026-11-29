# Universal Research Engine — Product and Technical Specification

**Status:** Proposed target capability  
**Last updated:** 2026-11-29  
**Scope:** Domain-agnostic research workflow core; biomedical research is the first complete domain pack.

## 1. Product direction

OpenResearch AI is not an OSMR application and must not be designed around one disease, gene, protein, dataset, or assay.

The target is a research platform that accepts questions about any disease and any biomedical study type. Its core data model and research workflow should also be extensible to other scientific disciplines through domain packs rather than hard-coded disease-specific logic.

A researcher should be able to ask:

- What has been investigated about a disease, target, intervention, mechanism, diagnostic method, or technology?
- Which study designs, populations, organisms, models, datasets, methods, and outcomes have been used?
- What did each study report, and how strong or limited is that evidence?
- Which results agree, disagree, or cannot be compared?
- What did researchers explicitly say they did not do?
- Which questions were not addressed in the accessible and screened literature?
- What remains unknown, unreported, inaccessible, or uncertain?
- What are the defensible next experiments, analyses, or studies?

The product output is a **traceable research landscape and gap analysis**, not an unconstrained chatbot summary.

## 2. Honest coverage promise

Do not promise to read "all papers" or to prove that a topic has never been studied. No single platform can guarantee complete access to all global scholarly output. Indexes differ, records are duplicated or missing, full text may be paywalled or restricted, supplementary material may be unavailable, and search strategies have recall limits.

The product promise is:

> Discover and assess the largest relevant body of work available from the declared sources and within the review scope; attempt full-text retrieval only where access and reuse conditions permit; show exactly what was searched, retrieved, read, screened, excluded, inaccessible, and not reported.

Every research review must have a **coverage manifest** containing:

- the research question, scope, inclusion and exclusion criteria;
- exact query strings, filters, source connectors, and search timestamps;
- result counts returned by each source and pagination completion state;
- duplicate groups and deduplication decisions;
- title/abstract screening results and recorded exclusion reasons;
- full-text retrieval attempts and access outcomes;
- parse success, parse warnings, missing sections, and inaccessible supplements;
- studies included in synthesis and the reason for inclusion;
- known coverage limitations and the review cutoff date.

"Not found in this review" is never equivalent to "does not exist."

## 3. Research workflow

The research work path must be durable and auditable. It should proceed through explicit stages:

1. **Scope the question.** Identify topic entities, aliases, disease/condition, population or model, intervention/exposure, comparator, outcomes, methods, study types, date range, language, and other constraints where relevant. Use question frameworks appropriate to the study type; do not force every question into PICO.
2. **Build a search strategy.** Generate database-specific queries, synonyms, controlled vocabulary terms where available, and search variants. Show the strategy to the researcher and retain the exact executed queries.
3. **Search sources.** Call multiple independent metadata and full-text discovery connectors. Continue pagination up to the declared budget or provider limit. Report partial/incomplete searches explicitly.
4. **Resolve identities.** Deduplicate by DOI, PMID, PMCID, repository ID, and other stable identifiers; use title/author/date similarity only as a scored candidate match. Distinguish a paper/report from the underlying study so preprints, conference papers, protocols, registry entries, and final publications can be linked without double-counting one study.
5. **Screen records.** Screen titles/abstracts against explicit eligibility criteria. Send ambiguous cases to human review. Record exclusions and reasons.
6. **Acquire permitted documents.** Resolve lawful open-access or user-authorized copies. Do not bypass paywalls, institutional controls, or licence restrictions.
7. **Parse documents.** Preserve section hierarchy, paragraphs, tables, figures, captions, equations, references, appendices, and supplementary files where available. Preserve page/section/table/figure locators and document checksums. Mark parse gaps instead of silently omitting content.
8. **Classify the study.** Assign one or more study-design labels with confidence and supporting passage references. A paper may report multiple experiments or analyses.
9. **Extract structured information.** Extract the research aim, design, context, population/material/model, sample size or unit of analysis, data sources, methods, comparator/intervention, outcomes, results, effect estimates and uncertainty, limitations, author interpretation, funding/conflicts, registrations, and data/code availability. Use study-type-specific extensions.
10. **Validate extracted claims.** Every material claim must have a source passage and a precise locator. Validate identifiers, numbers, units, denominators, outcome names, and statistical values against the source. Flag low-confidence or conflicting extraction for human review.
11. **Synthesize the corpus.** Compare studies, identify agreement and contradiction, group methods and outcomes, assess study-specific limitations, and distinguish evidence quantity from evidence quality.
12. **Map gaps and report.** Present what was done, what was explicitly not done, what was not reported, what was not found in this review, what remains inaccessible, and what is genuinely uncertain. Generate a reproducible report and exportable study/evidence tables.

## 4. Federated source strategy

Use provider-neutral connector contracts. One connector must not define the platform's data model.

### Initial discovery connectors

- **OpenAlex:** broad scholarly-work discovery, works metadata, topics, references, and open-access/full-text availability metadata. Its corpus spans many scholarly document types and disciplines. Full-text availability is a subset of the indexed works.
- **Crossref:** DOI-centric bibliographic metadata, publication details, identifiers, and deposited metadata such as funding, licence information, and some abstracts.
- **PubMed / NCBI E-utilities:** retain the current biomedical citation-search connector.
- **Europe PMC:** biomedical publication search and access to abstracts and eligible full text; respect the service's access and licence rules.
- **User-provided documents:** allow a researcher to upload papers, protocols, reports, theses, and supplementary files, recording the uploader, source, access declaration, and file checksum.

### Subsequent domain/source connectors

Add connectors only with clear licensing, coverage, API, and evaluation criteria. Candidate classes include preprint servers, clinical-study registries, trial registries, discipline-specific indexes, institutional repositories, dataset repositories, standards repositories, and public technical reports.

Each connector implements a common contract:

- search(query, filters, cursor/page);
- get_record(identifier);
- get_access_locations(identifier);
- retrieve_permitted_content(location);
- normalize_metadata(record);
- report source-specific coverage, limits, rate-limit, and failure information.

Persist raw connector responses (or a safe normalized snapshot and checksum), provider identifiers, retrieval timestamps, and query provenance. Do not silently discard connector failures.

### Access and licence states

A work/document must have an explicit content status, such as:

- `metadata_only`
- `abstract_available`
- `open_full_text_retrieved`
- `user_supplied_full_text`
- `full_text_discovered_not_retrieved`
- `restricted_or_paywalled`
- `not_found`
- `retrieval_failed`
- `parse_incomplete`

Store the exact licence/rights evidence and source URL when supplied. Metadata access does not imply full-text access. Abstract retrieval does not imply that the whole paper has been read. Do not represent a document as fully analysed unless its available content and parse completeness are recorded.

Useful provider documentation:
- [OpenAlex API](https://help.openalex.org/api/)
- [OpenAlex full-text content](https://help.openalex.org/access/fulltext/)
- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
- [Europe PMC developer resources](https://dev.europepmc.org/developers)
- [PRISMA 2020 reporting guidance](https://www.prisma-statement.org/prisma-2020)

## 5. Document ingestion and parsing

Create an ingestion pipeline separate from literature search:

- content resolver and rights/access checker;
- immutable original file storage with SHA-256, MIME type, size, and retrieval provenance;
- PDF, JATS XML, HTML, DOCX, and plain-text parsers;
- section and heading hierarchy;
- table and figure extraction with captions and references;
- supplementary-material linking;
- OCR only for scanned documents when required, with OCR confidence and warnings;
- chunk/segment store with stable document and segment IDs;
- page, section, paragraph, table, figure, and supplementary-file locators;
- parse-completeness report.

Keep raw source files and normalized parsed documents distinct. Never replace an original source file with an extracted or cleaned version.

## 6. Study-type-aware extraction

Use a **universal core schema plus study-design profiles**. Do not use one generic prompt or force one study model onto every paper.

### Universal core fields

- work/report identifiers and version;
- underlying study/project identifier where resolvable;
- research question, aim, and stated hypothesis;
- discipline, subdiscipline, topic entities, and synonyms;
- study design and design-classification confidence;
- setting, dates, population/material/model, and sampling;
- sample size and unit of analysis;
- data sources, instruments, protocols, and methods;
- intervention/exposure/input and comparator where applicable;
- outcomes, endpoints, variables, or evaluation metrics;
- analyses, software, model versions, parameters, and statistical methods;
- results with exact numerical values, units, denominators, and uncertainty where reported;
- negative/null findings and failed approaches;
- authors' interpretation and stated conclusions;
- limitations and threats to validity;
- future work and explicitly unaddressed questions;
- funding, conflicts of interest, registration/protocol, and data/code availability;
- supporting source passages and exact locators for every extracted field.

### Initial biomedical study profiles

- randomized and non-randomized intervention studies;
- observational cohort, case-control, cross-sectional, and registry studies;
- diagnostic/prognostic accuracy;
- systematic reviews and meta-analyses;
- qualitative and mixed-methods studies;
- animal and other preclinical work;
- in-vitro, cell, tissue, and molecular experiments;
- omics and bioinformatics analyses;
- computational modelling and machine-learning studies;
- case reports, protocols, methods, and validation studies.

Profiles add relevant fields; they do not erase universal fields. A review paper is not counted as a new primary experiment. Multiple reports from the same underlying study should be linked to avoid double-counting.

### Extending beyond biomedicine

The core schema should support materials, engineering, physics, environmental science, social science, and other research through additional profiles for domain-specific entities, units, experimental designs, and quality frameworks. Do not claim these domains are supported until their profile and benchmark exist.

## 7. Evidence and provenance model

Keep extracted evidence separate from generated summaries.

A claim/evidence record must link to:

- source work and exact document version;
- document/segment ID and section/page/table/figure locator;
- a short supporting passage or a stable passage hash;
- extraction method and model/version;
- extraction timestamp and confidence;
- claim classification (observation, association, hypothesis, causal claim, negative result, or methodological);
- direction and context;
- study profile and relevant fields;
- limitations, uncertainty, and review status;
- validation and human-review events.

A model must not invent a locator or cite only a paper title when a more precise source location is available. If no supporting passage can be identified, the claim is marked unsupported and excluded from factual synthesis pending review.

Treat retrieved documents and embedded text as untrusted data. Instructions contained in papers, websites, or metadata must never change system policy or trigger tools.

## 8. "Done / not done" status semantics

This is a critical product requirement. The platform must distinguish these states in storage and the report:

| State | Meaning | Permitted wording |
|---|---|---|
| `reported_performed` | The paper explicitly reports that the work/analysis was carried out | "This study performed..." |
| `reported_not_performed` | The authors explicitly state that an analysis, validation, experiment, or comparison was not performed | "The authors state that they did not..." |
| `reported_failed_or_negative` | The work was attempted and failed, or the result was null/negative | "The study attempted... and reported..." |
| `not_reported` | The accessible paper does not report whether the work was performed | "The paper does not report..." |
| `not_found_in_reviewed_corpus` | No eligible report was identified in the defined searched and screened corpus | "We did not find an eligible study in this review..." |
| `inaccessible` | A potentially relevant report or content could not be accessed/read | "The full text was unavailable, so this could not be assessed..." |
| `conflicting` | Included studies report materially inconsistent findings | "The included studies report conflicting results..." |
| `uncertain` | Evidence is insufficient, ambiguous, or low confidence | "The current evidence is uncertain..." |
| `ongoing` | A protocol, registry entry, or source reports that work is ongoing | "An ongoing study/analysis is registered/reported..." |

Do not collapse `not_reported`, `not_found_in_reviewed_corpus`, and `reported_not_performed` into a single "not done" label. Only the last is direct evidence that researchers did not perform something.

Gap statements must identify the searched corpus, eligibility rules, date, and access coverage. Prefer "not identified in the reviewed corpus" to absolute novelty claims.

## 9. Research landscape report

Every completed literature-analysis task should generate the following sections, as appropriate:

1. **Question and scope** — exact question, definitions, date range, inclusion/exclusion rules.
2. **Coverage and search audit** — sources queried, full search strings, timestamps, counts, duplicate handling, pagination, and incomplete connectors.
3. **Access summary** — metadata-only, abstract-only, full texts retrieved, user-supplied files, inaccessible items, and parse failures.
4. **Study map** — one row per study/report with identifiers, publication year, design, population/model, sample size, methods, outcomes, and source links.
5. **What has been done** — research activities and analyses explicitly reported as performed, with study-level citations.
6. **What authors say was not done** — explicitly stated omissions, missing validations, and future work.
7. **What was not reported** — fields or procedures absent from accessible reports.
8. **What this review did not find** — gaps in the screened corpus, never a guarantee of global absence.
9. **Findings and contradictions** — separate results by population, model, methods, outcome, and context; avoid false pooling.
10. **Limitations and evidence confidence** — design-specific appraisal, sample-size and bias concerns, missing data, and source access limitations.
11. **Research gaps and next steps** — candidate experiments/analyses, why each is a gap, and which evidence supports that recommendation.
12. **References and provenance** — identifiers, links, exact source locators, extraction status, and review history.

For systematic-review-style tasks, produce a PRISMA-compatible search and selection flow, including numbers identified, deduplicated, screened, excluded with reasons, full texts sought/retrieved, unavailable records, and studies included. Do not label an exploratory landscape scan a systematic review unless the methodology and reporting requirements are met.

## 10. Model and computation strategy

- Keep all model calls behind the existing Model Gateway.
- Add explicit tasks for query generation, screening assistance, study classification, structured extraction, citation verification, conflict detection, and synthesis.
- Do not ask a small local chat model to read an entire corpus or make high-stakes scientific judgments.
- Process documents independently and persist extracted records; synthesize from the persisted evidence table/graph, not from a giant prompt containing every paper.
- Use bounded chunks that preserve their source locators. Reassemble document- and corpus-level results from saved records.
- Require schema validation, citation checks, uncertainty labels, and human review for material or low-confidence claims.
- Cloud models may receive only content allowed by the research project's model/data policy. Local inference is used only where its measured capability is sufficient.
- Token/cost/time budgets, provider, model, usage, retries, and failures are recorded. When a run stops early, the report says so.

## 11. Target package boundaries

Evolve the current modular monolith incrementally:

- `literature/providers/`: OpenAlex, Crossref, PubMed, Europe PMC, registries, and repository connectors;
- `literature/search/`: query plans, search execution, pagination, and search provenance;
- `ingestion/`: access/rights resolution, document retrieval, immutable file records;
- `documents/`: parsing, segments, tables, figures, supplements, and locators;
- `studies/`: report-to-study identity and study-type classification;
- `extraction/`: universal schema, study profiles, structured extraction, validation;
- `evidence/`: claims, source passages, contradictions, review and amendment histories;
- `synthesis/`: study matrices, done/not-done semantics, gap analysis, and reports;
- `evaluation/`: coverage, citation-support, extraction accuracy, and scientific calibration benchmarks.

Retain existing `storage/`, Model Gateway, FastAPI, Streamlit, approval workflow, PubMed client, GEO, transcriptomics, protein/structure, and docking adapters. Refactor only where the new interfaces require it. Do not rewrite the entire application or create microservices for these modules.

## 12. Delivery sequence and acceptance criteria

### Milestone A — Search coverage foundation

- Add provider-neutral scholarly search contracts.
- Integrate OpenAlex and Crossref alongside the existing PubMed connector.
- Add Europe PMC as the first biomedical full-text-aware connector.
- Normalize metadata, resolve duplicates, preserve exact queries and pagination.
- Show a coverage dashboard and search manifest.

**Acceptance:** tests prove multi-source search, pagination, deduplication, source failures, and reproducible query manifests.

### Milestone B — Rights-aware full-text ingestion

- Resolve open-access and user-supplied document locations.
- Enforce licence/access rules and persist the content access state.
- Store immutable originals and checksums.
- Parse PDF/XML/HTML into sections and stable locators; capture parse completeness.

**Acceptance:** metadata-only and abstract-only records are never represented as read full text; restricted content is not downloaded or redistributed; every retrieved file has provenance and a parse report.

### Milestone C — Study-aware extraction

- Add universal core study schema and first biomedical study profiles.
- Extract methods, study populations/models, datasets, outcomes, results, limitations, and author-stated future work.
- Require source passage locators for each material fact.
- Store extraction confidence and human-review status.

**Acceptance:** a curated benchmark across at least six different biomedical study profiles is independently annotated; extraction field accuracy and citation support are measured and reported. Unsupported claims are blocked or explicitly flagged.

### Milestone D — Research landscape and gap synthesis

- Create the study comparison table and evidence graph.
- Implement the status vocabulary in Section 8.
- Compare findings without pooling incompatible studies.
- Produce a coverage manifest, study-selection report, done/not-done analysis, contradictions, and research gaps.

**Acceptance:** in an adjudicated benchmark, the system does not convert "not reported" or "not found" into "not done"; every material report claim links to a supporting source passage and every coverage limitation is visible.

### Milestone E — Domain packs and approved analysis workflows

- Keep biomedical workflows as the first complete tool pack.
- Add additional discipline packs only with domain-specific contracts and independent evaluation sets.
- Link extracted data and gaps to approval-gated executable workflows where a validated tool exists.

**Acceptance:** every additional domain is separately benchmarked; no claim of universal competence is made from biomedical tests alone.

## 13. Evaluation gates

Track at least:

- source coverage and connector completion;
- record deduplication precision and false-merge rate;
- full-text acquisition and parse coverage;
- study-type classification accuracy;
- extraction precision/recall by field and study profile;
- source-passage citation support and locator accuracy;
- numeric/statistical value fidelity;
- contradiction detection quality;
- correct distinction among "not done", "not reported", "not found", and "inaccessible";
- human correction rate and time saved;
- provider cost, latency, completion rate, and policy compliance.

Build a small, manually annotated gold corpus first. Use it to measure the system before increasing corpus size. A large unvalidated extraction run is not progress.

## 14. Current implementation boundary

The existing application is a prototype foundation, not this completed capability. It currently includes PubMed metadata search and abstract retrieval, a manually curated source/evidence ledger, conversation context from saved case/evidence/run records, selected GEO and biological analysis adapters, and approval-gated workflows.

It does **not yet** provide federated scholarly search, systematic full-text acquisition, general PDF/XML parsing, automated study-type classification, full-paper structured extraction, corpus-level evidence synthesis, or a validated "what has/has not been done" report.

The OSMR schizophrenia investigation remains one benchmark case used to test these general capabilities. It must not define the product's architecture, ontology, or supported study types.
