# Molecular docking backend plugin adapter — integration proposal

## Why the registrar adapter is not implemented on this branch

This branch does not contain the core plugin framework: the backend plugin API, manifest model, registry and PluginRegistrar assigned to Workstream 01 are not present. The workstream contract explicitly says not to invent those interfaces. A plugin registration module importing a speculative registrar would be unimportable and could falsely advertise an installed plugin.

The current Vina endpoint is declared inline in src/openresearch/api/app.py; it is not an APIRouter that a plugin registrar can register. Re-implementing its body here would duplicate run-state, approval, artifact and executor orchestration.

## Required integration from core

Once the registrar lands, the integration lead should coordinate extraction of the existing route handler into a plugin-owned APIRouter (or an equivalent core-owned compatibility hook), preserving the legacy URL unchanged. The refactor must retain:

- DockingRequest validation from openresearch.contracts.docking.
- AutoDockVinaDockerExecutor from openresearch.docking.vina.
- execution_store.start_step(run_id, step_id, expected_operation="vina_docking") before work.
- Step failure/completion persistence and run-scoped artifact registration.
- Receptor/ligand extension, distinct-name and 100 MiB checks.
- SHA-256-pinned Docker image, network isolation, read-only root, dropped capabilities, memory/CPU/PID and timeout bounds.
- No receptor/ligand preparation, shell input, arbitrary paths or model-generated commands.

The frontend contribution in frontend/src/plugins/molecular-docking/ already uses the current API paths and can be mounted after Workstream 02 supplies its agreed typed host interface.

## Proposed plugin metadata

- ID: openresearch.molecular_docking
- Kind: research_capability
- Capability: molecular_docking.vina
- Permissions to map to the core's canonical identifiers: project.read, project.artifact.write, research_run.read, research_run.approve, scientific_tool.execute.
- Data handling: prepared structure files are stored as run-scoped artifacts; Vina itself has no external network destination.
- Resource declaration: bounded CPU, memory and wall-clock; execution is delegated to the existing pinned Docker image.
- Frontend host contribution: research run and results UI; host supplies active project/research scope.

This document is an integration proposal, not a valid registered plugin manifest. Add the actual manifest and plugin.py only after the core manifest and registrar contracts are present on the integration branch.
