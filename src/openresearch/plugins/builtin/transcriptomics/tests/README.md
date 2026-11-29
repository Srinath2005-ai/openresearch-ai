# Transcriptomics plugin test scope

The Python route test covers GEO Series metadata. The existing application suite remains the source of truth for raw-count validation, sample metadata matching, approval-bound step execution and Enrichr egress approval. Host-level tests still needed after shell integration: empty GEO result, missing run/step context, download/inspection errors, normalized-input rejection, replicate/metadata mismatch, external-transfer approval, loading and API error states. No React component-test harness exists in the current frontend package.
