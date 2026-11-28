from uuid import uuid4

import pytest
from pydantic import ValidationError

from openresearch.plugins.sequence.composition import (
    ProteinCompositionInput,
    ProteinCompositionTool,
)
from openresearch.tools.base import ToolExecutionContext


def make_context() -> ToolExecutionContext:
    return ToolExecutionContext(
        request_id=uuid4(),
        execution_id=uuid4(),
        project_id="benchmark",
        run_id="composition-test",
        correlation_id=uuid4(),
    )


def test_protein_composition_normalizes_and_counts_residues() -> None:
    inputs = ProteinCompositionInput(sequence="a c\nD", sequence_id="toy-protein")
    output = ProteinCompositionTool().execute(inputs, make_context())

    assert inputs.sequence == "ACD"
    assert output.sequence_length == 3
    assert output.residue_counts == {"A": 1, "C": 1, "D": 1}
    assert sum(output.fractional_composition.values()) == pytest.approx(1.0)
    assert output.estimated_molecular_weight_da == pytest.approx(
        71.0788 + 103.1388 + 115.0886 + 18.01528
    )
    assert output.sequence_id == "toy-protein"


def test_protein_composition_rejects_noncanonical_residues() -> None:
    with pytest.raises(ValidationError):
        ProteinCompositionInput(sequence="ACDX")


def test_protein_composition_rejects_empty_sequence() -> None:
    with pytest.raises(ValidationError):
        ProteinCompositionInput(sequence="   ")
