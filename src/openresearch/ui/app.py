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

st.title("OpenResearch AI")
st.caption("A research planning workspace — scientific execution is not enabled yet.")

with st.sidebar:
    st.subheader("Backend status")
    try:
        health_response = httpx.get(f"{api_url}/health", timeout=5.0)
        health_response.raise_for_status()
        health = health_response.json()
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
