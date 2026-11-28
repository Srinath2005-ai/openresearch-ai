# Agents subsystem

The first agent capability is a structured research planner. It accepts a validated ResearchRequest and returns a ResearchPlan validated against a Pydantic schema.

The planner:
- proposes methods and required inputs;
- identifies assumptions, risks, and limitations;
- marks steps that require human approval;
- does not claim that research or analysis has run;
- does not emit executable shell commands or call scientific tools.

Future orchestration may add state, retrieval, checkpoints, approvals, and recovery. The planner is not an autonomous executor.
