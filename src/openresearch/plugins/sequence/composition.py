"""Deterministic amino-acid composition and mass estimation tool."""

from pydantic import Field, field_validator

from openresearch.contracts.base import StrictContract
from openresearch.tools.base import ScientificTool, ToolExecutionContext, ToolSpec

# Average residue masses in daltons for unmodified amino-acid residues in a
# peptide chain. Add one water molecule for the free N- and C-termini.
_RESIDUE_MASS_DA: dict[str, float] = {
    "A": 71.0788,
    "R": 156.1875,
    "N": 114.1038,
    "D": 115.0886,
    "C": 103.1388,
    "E": 129.1155,
    "Q": 128.1307,
    "G": 57.0519,
    "H": 137.1411,
    "I": 113.1594,
    "L": 113.1594,
    "K": 128.1741,
    "M": 131.1926,
    "F": 147.1766,
    "P": 97.1167,
    "S": 87.0782,
    "T": 101.1051,
    "W": 186.2132,
    "Y": 163.1760,
    "V": 99.1326,
}
_CANONICAL_RESIDUES = "".join(_RESIDUE_MASS_DA)
_WATER_MASS_DA = 18.01528


class ProteinCompositionInput(StrictContract):
    """Protein sequence input; whitespace is ignored and residues are uppercased."""

    sequence: str = Field(
        min_length=1,
        max_length=100_000,
        pattern=f"^[{_CANONICAL_RESIDUES}]+$",
        description="Protein sequence using the 20 canonical one-letter amino-acid codes.",
    )
    sequence_id: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("sequence", mode="before")
    @classmethod
    def normalize_sequence(cls, value: object) -> object:
        if isinstance(value, str):
            return "".join(value.split()).upper()
        return value


class ProteinCompositionOutput(StrictContract):
    """Computed protein composition and approximate unmodified molecular mass."""

    sequence_id: str | None = None
    sequence_length: int = Field(gt=0)
    residue_counts: dict[str, int]
    fractional_composition: dict[str, float]
    estimated_molecular_weight_da: float = Field(gt=0)
    mass_method: str = "average_residue_mass_plus_water"
    limitations: list[str] = Field(default_factory=list)


class ProteinCompositionTool(
    ScientificTool[ProteinCompositionInput, ProteinCompositionOutput]
):
    """Calculate canonical-residue counts, fractions, and estimated peptide mass."""

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            tool_id="protein.sequence.composition",
            version="0.1.0",
            name="Protein sequence composition",
            description=(
                "Validate a canonical amino-acid sequence and calculate residue "
                "counts, fractional composition, and approximate unmodified mass."
            ),
            input_model=ProteinCompositionInput,
            output_model=ProteinCompositionOutput,
            requires_approval=False,
        )

    def execute(
        self,
        inputs: ProteinCompositionInput,
        context: ToolExecutionContext,
    ) -> ProteinCompositionOutput:
        del context  # This deterministic calculation does not need run context.
        sequence = inputs.sequence
        length = len(sequence)
        counts = {residue: sequence.count(residue) for residue in _CANONICAL_RESIDUES}
        counts = {residue: count for residue, count in counts.items() if count > 0}
        fractions = {residue: count / length for residue, count in counts.items()}
        mass = sum(
            _RESIDUE_MASS_DA[residue] * count
            for residue, count in counts.items()
        ) + _WATER_MASS_DA

        return ProteinCompositionOutput(
            sequence_id=inputs.sequence_id,
            sequence_length=length,
            residue_counts=counts,
            fractional_composition=fractions,
            estimated_molecular_weight_da=mass,
            limitations=[
                "Mass is an estimate for an unmodified peptide with free termini.",
                "Post-translational modifications, disulfide formation, bound cofactors, "
                "and non-canonical residues are not modeled.",
            ],
        )
