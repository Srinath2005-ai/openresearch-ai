import test from "node:test";
import assert from "node:assert/strict";
import {
  canExecuteDocking,
  inspectPdbqtText,
  validateDockingParameters,
  validatePdbqtSelection,
} from "../domain.mjs";

function atomLine(serial, x = 10, y = 11, z = 12, residue = "LIG", atomType = "C") {
  const serialText = String(serial).padStart(5, " ");
  const atomName = "C" + String(serial).padStart(3, " ");
  return "ATOM  " + serialText + " " + atomName.padEnd(4, " ") + " " +
    residue.padStart(3, " ") + " A" + String(serial).padStart(4, " ") + "    " +
    x.toFixed(3).padStart(8, " ") +
    y.toFixed(3).padStart(8, " ") +
    z.toFixed(3).padStart(8, " ") +
    "  1.00  0.00    0.000 " + atomType;
}

test("rejects non-PDBQT extensions and oversized uploads", () => {
  const errors = validatePdbqtSelection(
    { name: "receptor.pdb", size: 200 },
    { name: "ligand.pdbqt", size: 100 * 1024 * 1024 + 1 },
  );
  assert.ok(errors.some((item) => item.includes(".pdbqt")));
  assert.ok(errors.some((item) => item.includes("100 MB")));
});

test("rejects empty, duplicate and path-like input files", () => {
  const emptyErrors = validatePdbqtSelection(
    { name: "same.pdbqt", size: 0 },
    { name: "ligand.pdbqt", size: 10 },
  );
  assert.ok(emptyErrors.some((item) => item.includes("empty")));

  const duplicateErrors = validatePdbqtSelection(
    { name: "same.pdbqt", size: 10 },
    { name: "same.pdbqt", size: 10 },
  );
  assert.ok(duplicateErrors.some((item) => item.includes("different files")));

  const pathErrors = validatePdbqtSelection(
    { name: "../receptor.pdbqt", size: 10 },
    { name: "ligand.pdbqt", size: 10 },
  );
  assert.ok(pathErrors.some((item) => item.includes("path")));
});

test("previews atom count, residues, atom types and malformed coordinates", () => {
  const preview = inspectPdbqtText(
    atomLine(1) + "\n" + atomLine(2, 13, 14, 15, "ALA", "OA"),
  );
  assert.equal(preview.atomCount, 2);
  assert.equal(preview.residueCount, 2);
  assert.deepEqual(preview.atomTypes, ["C", "OA"]);
  assert.equal(preview.malformedCoordinateCount, 0);
});

test("requires a docking operation and exact approved run/step state", () => {
  const step = {
    run_id: "run-1",
    execution_operation: "vina_docking",
    approval_status: "approved",
    status: "approved",
  };
  assert.equal(canExecuteDocking({ run_id: "run-1", status: "approved" }, step), true);
  assert.equal(canExecuteDocking({ run_id: "run-1", status: "awaiting_approval" }, step), false);
  assert.equal(canExecuteDocking({ run_id: "run-1", status: "approved" }, {
    ...step,
    approval_status: "pending",
  }), false);
  assert.equal(canExecuteDocking({ run_id: "run-2", status: "approved" }, step), false);
  assert.equal(canExecuteDocking({ run_id: "run-1", status: "approved" }, {
    ...step,
    execution_operation: "differential_expression",
  }), false);
});

test("enforces justification and bounded Vina parameters", () => {
  const valid = {
    justification: "A biologically motivated binding-site hypothesis was selected from reviewed structural evidence.",
    center_x: 0, center_y: 0, center_z: 0,
    size_x: 20, size_y: 20, size_z: 20,
    exhaustiveness: 8, num_modes: 9, cpu_count: 2, timeout_seconds: 900,
  };
  assert.deepEqual(validateDockingParameters(valid), []);
  assert.ok(validateDockingParameters({
    ...valid,
    justification: "too short",
    cpu_count: 16,
    timeout_seconds: 99999,
    size_x: 2,
  }).length >= 4);
});

test("flags short atom records with absent coordinate columns", () => {
  const preview = inspectPdbqtText("ATOM  00001");
  assert.equal(preview.atomCount, 1);
  assert.equal(preview.malformedCoordinateCount, 1);
});

test("requires integer-only Vina execution limits", () => {
  const valid = {
    justification: "A biologically motivated binding-site hypothesis was selected from reviewed structural evidence.",
    center_x: 0, center_y: 0, center_z: 0,
    size_x: 20, size_y: 20, size_z: 20,
    exhaustiveness: 8, num_modes: 9, cpu_count: 2, timeout_seconds: 900,
  };
  assert.ok(validateDockingParameters({ ...valid, exhaustiveness: 8.5 }).some((item) => item.includes("whole number")));
  assert.ok(validateDockingParameters({ ...valid, timeout_seconds: 900.5 }).some((item) => item.includes("whole number")));
});

test("rejects blank or non-finite numeric fields rather than coercing them to zero", () => {
  const valid = {
    justification: "A biologically motivated binding-site hypothesis was selected from reviewed structural evidence.",
    center_x: 0, center_y: 0, center_z: 0,
    size_x: 20, size_y: 20, size_z: 20,
    exhaustiveness: 8, num_modes: 9, cpu_count: 2, timeout_seconds: 900,
  };
  assert.ok(validateDockingParameters({ ...valid, center_x: Number.NaN }).some((item) => item.includes("center_x")));
  assert.ok(validateDockingParameters({ ...valid, size_z: Number.NaN }).some((item) => item.includes("size_z")));
});
