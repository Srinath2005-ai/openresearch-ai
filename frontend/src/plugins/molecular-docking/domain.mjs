export const MAX_INPUT_BYTES = 100 * 1024 * 1024;
export const PREVIEW_BYTES = 2 * 1024 * 1024;

export function validatePdbqtSelection(receptor, ligand) {
  const errors = [];
  const files = [
    ["Receptor", receptor],
    ["Ligand", ligand],
  ];

  for (const [label, file] of files) {
    if (!file) {
      errors.push("Select both receptor and ligand PDBQT files.");
      continue;
    }

    if (typeof file.name !== "string" || !file.name.toLowerCase().endsWith(".pdbqt")) {
      errors.push(label + " file must have a .pdbqt extension.");
    }
    if (file.name === "." || file.name === ".." || /[\\/]/.test(file.name)) {
      errors.push(label + " filename must not contain a path.");
    }
    if (file.name.length > 200) {
      errors.push(label + " filename must be 200 characters or fewer.");
    }
    if (!Number.isFinite(file.size) || file.size <= 0) {
      errors.push(label + " file must not be empty.");
    } else if (file.size > MAX_INPUT_BYTES) {
      errors.push(label + " file must be no larger than 100 MB.");
    }
  }

  if (receptor && ligand && (receptor === ligand || receptor.name === ligand.name)) {
    errors.push("Receptor and ligand must be different files with different filenames.");
  }

  return [...new Set(errors)];
}

export function inspectPdbqtText(text) {
  const atomLines = String(text)
    .split(/\r?\n/)
    .filter((line) => /^(ATOM  |HETATM)/.test(line));
  const atomTypes = new Set();
  const residues = new Set();
  let malformedCoordinateCount = 0;

  for (const line of atomLines) {
    const coordinates = [
      line.slice(30, 38),
      line.slice(38, 46),
      line.slice(46, 54),
    ].map((value) => {
      const trimmed = value.trim();
      return trimmed.length > 0 ? Number(trimmed) : Number.NaN;
    });

    if (coordinates.some((value) => !Number.isFinite(value))) {
      malformedCoordinateCount += 1;
    }

    const tokens = line.trim().split(/\s+/);
    const atomType = tokens[tokens.length - 1] || "";
    if (atomType) atomTypes.add(atomType);

    const residue = line.slice(17, 27).trim();
    if (residue) residues.add(residue);
  }

  return {
    atomCount: atomLines.length,
    residueCount: residues.size,
    atomTypes: [...atomTypes].sort(),
    malformedCoordinateCount,
  };
}

export function validateDockingParameters(request) {
  const errors = [];
  const numericFields = [
    ["center_x", -500, 500],
    ["center_y", -500, 500],
    ["center_z", -500, 500],
    ["size_x", 5, 60],
    ["size_y", 5, 60],
    ["size_z", 5, 60],
    ["exhaustiveness", 1, 64],
    ["num_modes", 1, 20],
    ["cpu_count", 1, 4],
    ["timeout_seconds", 30, 3600],
  ];

  if (typeof request.justification !== "string" ||
      request.justification.trim().length < 50) {
    errors.push("Provide a scientific justification of at least 50 characters.");
  } else if (request.justification.trim().length > 4000) {
    errors.push("Scientific justification must be 4,000 characters or fewer.");
  }

  const integerFields = new Set([
    "exhaustiveness",
    "num_modes",
    "cpu_count",
    "timeout_seconds",
  ]);
  for (const [field, minimum, maximum] of numericFields) {
    const value = request[field];
    if (!Number.isFinite(value) || value < minimum || value > maximum) {
      errors.push(field + " must be between " + minimum + " and " + maximum + ".");
    } else if (integerFields.has(field) && !Number.isInteger(value)) {
      errors.push(field + " must be a whole number.");
    }
  }

  return errors;
}

export function canExecuteDocking(run, step) {
  if (!run || !step) return false;
  const runCanExecute = run.status === "approved" || run.status === "running";
  return runCanExecute &&
    step.run_id === run.run_id &&
    step.execution_operation === "vina_docking" &&
    step.approval_status === "approved" &&
    step.status === "approved";
}
