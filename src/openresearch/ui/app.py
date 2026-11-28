"""Streamlit browser workspace for OpenResearch AI."""

import os

import httpx
import streamlit as st

st.set_page_config(
    page_title="OpenResearch AI",
    page_icon="🔬",
    layout="wide",
)

api_url = os.getenv("OPENRESEARCH_API_URL", "http://127.0.0.1:8000").rstrip("/")
api_available = False

st.title("OpenResearch AI")
st.caption("A research planning workspace — scientific execution is not enabled yet.")

with st.sidebar:
    st.subheader("Backend status")
    try:
        health_response = httpx.get(f"{api_url}/health", timeout=5.0)
        health_response.raise_for_status()
        health = health_response.json()
        api_available = True
        st.success("API connected")
        st.write("LLM planning:", "Configured" if health["llm_configured"] else "Not configured")
        st.write(
            "Scientific execution:",
            "Enabled" if health["scientific_execution_enabled"] else "Disabled",
        )
    except httpx.HTTPError:
        st.error("API unavailable")
        st.caption(f"Expected API at {api_url}")

st.subheader("Start a research plan")
st.write(
    "Describe the scientific question. OpenResearch AI will ask the configured language "
    "model to produce a structured plan. It will not run scientific software."
)

with st.form("research_request"):
    question = st.text_area(
        "Research question",
        height=150,
        placeholder="What scientific question do you want to investigate?",
    )
    discipline = st.text_input("Scientific discipline (optional)")
    context = st.text_area(
        "Background or available data (optional)",
        height=100,
    )
    raw_constraints = st.text_area(
        "Constraints (one per line, optional)",
        height=90,
        placeholder="Available data, organism, tissue, compute limits, timeframe...",
    )
    submitted = st.form_submit_button("Generate research plan", type="primary")

if submitted:
    constraints = [line.strip() for line in raw_constraints.splitlines() if line.strip()]
    payload = {
        "question": question,
        "discipline": discipline.strip() or None,
        "context": context.strip() or None,
        "constraints": constraints,
    }
    try:
        with st.spinner("Generating and validating the proposed plan..."):
            response = httpx.post(
                f"{api_url}/api/v1/research/plans",
                json=payload,
                timeout=120.0,
            )
        if response.status_code == 503:
            st.error(response.json().get("detail", "Model is not configured."))
        else:
            response.raise_for_status()
            st.session_state["latest_research_plan"] = response.json()
    except httpx.TimeoutException:
        st.error("The model request timed out. Check the model server and try again.")
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:2_000]
        st.error(f"Research planning failed (HTTP {exc.response.status_code}): {detail}")
    except httpx.HTTPError as exc:
        st.error(f"Could not contact the OpenResearch API: {exc}")

plan = st.session_state.get("latest_research_plan")
if plan:
    st.divider()
    st.subheader("Proposed research plan")
    st.info("This is a model-generated proposal. No tools have been executed.")
    st.write(plan["summary"])

    for index, step in enumerate(plan["steps"], start=1):
        with st.expander(f"{index}. {step['title']}", expanded=index == 1):
            st.markdown(f"**Objective**\n\n{step['objective']}")
            st.markdown(f"**Method**\n\n{step['method']}")
            if step["inputs_needed"]:
                st.markdown("**Inputs needed**")
                for item in step["inputs_needed"]:
                    st.write(f"- {item}")
            if step["expected_outputs"]:
                st.markdown("**Expected outputs**")
                for item in step["expected_outputs"]:
                    st.write(f"- {item}")
            if step["approval_required"]:
                st.warning(step.get("approval_reason") or "Human approval will be required.")

    for label in ("assumptions", "risks", "limitations", "questions_for_researcher"):
        entries = plan.get(label, [])
        if entries:
            st.markdown(f"### {label.replace('_', ' ').title()}")
            for entry in entries:
                st.write(f"- {entry}")


st.divider()
st.header("Research evidence ledger")
st.caption(
    "Search PubMed for bibliographic metadata, save selected sources, and curate "
    "paraphrased claims. Full text is not downloaded or indexed."
)
st.warning(
    "Claims start as unreviewed. An accepted status records a review action; it does not "
    "prove that the underlying science is valid. Verify every claim against its cited source."
)

if not api_available:
    st.info("Connect the API to use persistent research cases and the evidence ledger.")
else:
    try:
        cases_response = httpx.get(f"{api_url}/api/v1/research/cases", timeout=10.0)
        cases_response.raise_for_status()
        cases = cases_response.json()
    except httpx.HTTPError as exc:
        cases = []
        st.error(f"Could not load research cases: {exc}")

    with st.expander("Create a research case", expanded=not cases):
        with st.form("create_research_case"):
            case_question = st.text_area(
                "Research question",
                placeholder=(
                    "What specific scientific question will this evidence collection address?"
                ),
                height=100,
            )
            case_discipline = st.text_input("Discipline (optional)")
            case_context = st.text_area("Background/context (optional)", height=70)
            case_constraints = st.text_area(
                "Constraints (one per line, optional)",
                placeholder="Evidence cutoff, organism, population, analysis limitations...",
            )
            create_case_clicked = st.form_submit_button("Create research case")
        if create_case_clicked:
            case_payload = {
                "question": case_question,
                "discipline": case_discipline.strip() or None,
                "context": case_context.strip() or None,
                "constraints": [
                    item.strip() for item in case_constraints.splitlines() if item.strip()
                ],
            }
            try:
                response = httpx.post(
                    f"{api_url}/api/v1/research/cases",
                    json=case_payload,
                    timeout=20.0,
                )
                response.raise_for_status()
                st.success(f"Research case created: {response.json()['research_id']}")
                cases_response = httpx.get(
                    f"{api_url}/api/v1/research/cases",
                    timeout=10.0,
                )
                cases_response.raise_for_status()
                cases = cases_response.json()
            except httpx.HTTPError as exc:
                st.error(f"Could not create research case: {exc}")

    if cases:
        case_labels = {
            f"{case['question'][:90]} ({case['research_id'][:8]})": case["research_id"]
            for case in cases
        }
        selected_case_label = st.selectbox(
            "Active research case",
            options=list(case_labels),
            key="evidence_active_case",
        )
        research_id = case_labels[selected_case_label]

        st.subheader("Search PubMed literature")
        st.caption(
            "Results are bibliographic metadata candidates from NCBI PubMed. "
            "Search results are not automatically saved; use the button for each source "
            "you want to add to this research case."
        )
        with st.form("pubmed_search"):
            pubmed_query = st.text_input(
                "PubMed query",
                placeholder='OSMR AND (schizophrenia OR psychosis)',
            )
            pubmed_limit = st.slider("Maximum results", min_value=1, max_value=50, value=20)
            search_pubmed_clicked = st.form_submit_button("Search PubMed")
        if search_pubmed_clicked:
            try:
                search_response = httpx.get(
                    f"{api_url}/api/v1/literature/pubmed/search",
                    params={"query": pubmed_query, "limit": pubmed_limit},
                    timeout=45.0,
                )
                search_response.raise_for_status()
                st.session_state["pubmed_search_results"] = search_response.json()
                st.session_state["pubmed_saved_ids"] = []
            except httpx.HTTPStatusError as exc:
                st.error(
                    f"PubMed search failed (HTTP {exc.response.status_code}): "
                    f"{exc.response.text[:1_000]}"
                )
            except httpx.HTTPError as exc:
                st.error(f"Could not contact PubMed search service: {exc}")

        pubmed_results = st.session_state.get("pubmed_search_results")
        if pubmed_results:
            st.write(
                f"PubMed returned {pubmed_results['total_results']} matching records; "
                f"showing {len(pubmed_results['results'])}."
            )
            for article in pubmed_results["results"]:
                with st.container(border=True):
                    st.markdown(f"**{article['title']}**")
                    authors_text = ", ".join(article.get("authors", [])) or "Authors not listed"
                    journal_text = article.get("journal") or "Journal not listed"
                    year_text = article.get("publication_year") or "Year not listed"
                    st.caption(
                        f"{authors_text} · {journal_text} · {year_text} · PMID {article['pmid']}"
                    )
                    if article.get("doi"):
                        st.caption(f"DOI: {article['doi']}")
                    st.markdown(f"[View PubMed record]({article['url']})")
                    saved_ids = st.session_state.get("pubmed_saved_ids", [])
                    if article["pmid"] in saved_ids:
                        st.success("Source registered in the evidence ledger.")
                    elif st.button(
                        f"Save source {article['pmid']}",
                        key=f"save_pubmed_{research_id}_{article['pmid']}",
                    ):
                        source_payload = {
                            "source_type": "journal_article",
                            "title": article["title"],
                            "authors": article.get("authors", []),
                            "publication_year": article.get("publication_year"),
                            "doi": article.get("doi"),
                            "pmid": article["pmid"],
                            "url": article["url"],
                            "journal_or_repository": article.get("journal"),
                            "access_level": "metadata_only",
                            "license_or_terms": (
                                "Bibliographic metadata retrieved from PubMed. "
                                "Full-text availability and reuse rights have not been checked."
                            ),
                        }
                        try:
                            save_response = httpx.post(
                                f"{api_url}/api/v1/research/sources",
                                json=source_payload,
                                timeout=20.0,
                            )
                            if save_response.status_code == 409:
                                st.session_state["pubmed_saved_ids"] = [
                                    *saved_ids,
                                    article["pmid"],
                                ]
                                st.info("This source is already registered.")
                            else:
                                save_response.raise_for_status()
                                st.session_state["pubmed_saved_ids"] = [
                                    *saved_ids,
                                    article["pmid"],
                                ]
                                st.success("Source registered. You can now add claims below.")
                        except httpx.HTTPError as exc:
                            st.error(f"Could not save PubMed source: {exc}")

        st.subheader("Register a source manually")
        with st.form("register_evidence_source"):
            source_type = st.selectbox(
                "Source type",
                ["journal_article", "preprint", "dataset", "protocol", "software", "other"],
            )
            source_title = st.text_input("Title")
            source_authors = st.text_area("Authors (one per line, optional)", height=70)
            source_year = st.number_input(
                "Publication year (optional)",
                min_value=1600,
                max_value=2200,
                value=2026,
            )
            source_doi = st.text_input("DOI (optional)")
            source_pmid = st.text_input("PubMed ID / PMID (optional)")
            source_url = st.text_input("URL (optional)")
            source_journal = st.text_input("Journal or repository (optional)")
            source_access = st.selectbox(
                "What did you access?",
                ["not_accessed", "metadata_only", "abstract", "full_text"],
            )
            source_terms = st.text_area("License or access terms (optional)", height=60)
            register_source_clicked = st.form_submit_button("Register source")
        if register_source_clicked:
            source_payload = {
                "source_type": source_type,
                "title": source_title,
                "authors": [item.strip() for item in source_authors.splitlines() if item.strip()],
                "publication_year": int(source_year) if source_year else None,
                "doi": source_doi.strip() or None,
                "pmid": source_pmid.strip() or None,
                "url": source_url.strip() or None,
                "journal_or_repository": source_journal.strip() or None,
                "access_level": source_access,
                "license_or_terms": source_terms.strip() or None,
            }
            try:
                response = httpx.post(
                    f"{api_url}/api/v1/research/sources",
                    json=source_payload,
                    timeout=20.0,
                )
                response.raise_for_status()
                st.success(f"Source registered: {response.json()['source_id']}")
            except httpx.HTTPStatusError as exc:
                st.error(
                    f"Source registration failed (HTTP {exc.response.status_code}): "
                    f"{exc.response.text[:1_000]}"
                )
            except httpx.HTTPError as exc:
                st.error(f"Could not register source: {exc}")

        try:
            sources_response = httpx.get(f"{api_url}/api/v1/research/sources", timeout=10.0)
            sources_response.raise_for_status()
            sources = sources_response.json()
        except httpx.HTTPError as exc:
            sources = []
            st.error(f"Could not load sources: {exc}")

        st.subheader("Curate a claim from a source")
        if not sources:
            st.info("Register a source before adding a claim.")
        else:
            source_labels = {
                f"{source['title'][:90]} ({source['source_id'][:8]})": source["source_id"]
                for source in sources
            }
            with st.form("create_evidence_claim"):
                selected_source_label = st.selectbox(
                    "Source",
                    options=list(source_labels),
                )
                claim_text = st.text_area(
                    "Paraphrased claim",
                    height=100,
                    help="Write a concise paraphrase; do not paste extended text from the source.",
                )
                claim_type = st.selectbox(
                    "Claim type",
                    [
                        "observation",
                        "association",
                        "mechanistic_hypothesis",
                        "causal_claim",
                        "negative_result",
                        "methodological",
                    ],
                )
                direction = st.selectbox(
                    "Relationship to the research question",
                    ["supports", "contradicts", "contextualizes", "unclear"],
                )
                assessment_level = st.selectbox(
                    "Provisional assessment",
                    ["not_assessed", "low", "moderate", "high"],
                )
                assessment_basis = st.text_area(
                    "Assessment basis (required unless not assessed)",
                    height=70,
                )
                study_design = st.text_input("Study design")
                organism_or_population = st.text_input("Organism or population (optional)")
                method_summary = st.text_area("Method summary (optional)", height=70)
                claim_limitations = st.text_area(
                    "Limitations (one per line, optional)",
                    height=70,
                )
                source_locator = st.text_input(
                    "Source locator",
                    placeholder="For example: Abstract, Results, Figure 2, Table 1, page 6",
                )
                curation_method = st.selectbox(
                    "Curation method",
                    ["human_entered", "ai_assisted"],
                )
                create_claim_clicked = st.form_submit_button("Add evidence claim")
            if create_claim_clicked:
                claim_payload = {
                    "research_id": research_id,
                    "source_id": source_labels[selected_source_label],
                    "claim_text": claim_text,
                    "claim_type": claim_type,
                    "direction": direction,
                    "assessment_level": assessment_level,
                    "assessment_basis": assessment_basis.strip() or None,
                    "study_design": study_design,
                    "organism_or_population": organism_or_population.strip() or None,
                    "method_summary": method_summary.strip() or None,
                    "limitations": [
                        item.strip() for item in claim_limitations.splitlines() if item.strip()
                    ],
                    "source_locator": source_locator,
                    "curation_method": curation_method,
                }
                try:
                    response = httpx.post(
                        f"{api_url}/api/v1/research/evidence",
                        json=claim_payload,
                        timeout=20.0,
                    )
                    response.raise_for_status()
                    st.success(
                        f"Evidence claim added as unreviewed: {response.json()['evidence_id']}"
                    )
                except httpx.HTTPStatusError as exc:
                    st.error(
                        f"Evidence entry failed (HTTP {exc.response.status_code}): "
                        f"{exc.response.text[:1_000]}"
                    )
                except httpx.HTTPError as exc:
                    st.error(f"Could not add evidence claim: {exc}")

        st.subheader("Evidence collected for this case")
        try:
            evidence_response = httpx.get(
                f"{api_url}/api/v1/research/evidence",
                params={"research_id": research_id, "limit": 200},
                timeout=10.0,
            )
            evidence_response.raise_for_status()
            evidence_records = evidence_response.json()
        except httpx.HTTPError as exc:
            evidence_records = []
            st.error(f"Could not load evidence records: {exc}")

        sources_by_id = {source["source_id"]: source for source in sources}
        if not evidence_records:
            st.info("No evidence claims have been added to this case yet.")
        for record in evidence_records:
            source = sources_by_id.get(record["source_id"], {})
            with st.expander(f"{record['review_status'].upper()} · {record['claim_text'][:100]}"):
                st.write(record["claim_text"])
                st.caption(
                    f"Source: {source.get('title', record['source_id'])} · "
                    f"Locator: {record['source_locator']}"
                )
                st.write(
                    f"**Classification:** {record['claim_type']} · "
                    f"**Direction:** {record['direction']} · "
                    f"**Assessment:** {record['assessment_level']}"
                )
                if record.get("assessment_basis"):
                    st.write(f"**Assessment basis:** {record['assessment_basis']}")
                if record.get("study_design"):
                    st.write(f"**Study design:** {record['study_design']}")
                if record.get("organism_or_population"):
                    st.write(f"**Population/model:** {record['organism_or_population']}")
                if record.get("method_summary"):
                    st.write(f"**Method:** {record['method_summary']}")
                for limitation in record.get("limitations", []):
                    st.write(f"- Limitation: {limitation}")
                if record["review_status"] == "unreviewed":
                    with st.form(f"review_{record['evidence_id']}"):
                        new_status = st.selectbox(
                            "Review decision",
                            ["accepted", "rejected", "needs_revision"],
                            key=f"status_{record['evidence_id']}",
                        )
                        review_note = st.text_area(
                            "Review note (optional)",
                            key=f"note_{record['evidence_id']}",
                        )
                        review_clicked = st.form_submit_button("Record review decision")
                    if review_clicked:
                        try:
                            review_response = httpx.post(
                                f"{api_url}/api/v1/research/evidence/"
                                f"{record['evidence_id']}/review",
                                json={
                                    "status": new_status,
                                    "note": review_note.strip() or None,
                                },
                                timeout=20.0,
                            )
                            review_response.raise_for_status()
                            st.success("Review decision recorded. Refresh the page to see it.")
                        except httpx.HTTPError as exc:
                            st.error(f"Could not record review: {exc}")
                try:
                    history_response = httpx.get(
                        f"{api_url}/api/v1/research/evidence/{record['evidence_id']}/reviews",
                        timeout=10.0,
                    )
                    history_response.raise_for_status()
                    history = history_response.json()
                    if history:
                        st.markdown("**Review history**")
                        for event in history:
                            st.write(
                                f"{event['previous_status']} → {event['new_status']} "
                                f"({event['created_at']})"
                            )
                            if event.get("note"):
                                st.caption(event["note"])
                except httpx.HTTPError:
                    st.caption("Review history could not be loaded.")
    else:
        st.info("Create a research case before adding source-linked evidence.")
