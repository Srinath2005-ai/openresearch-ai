"""Tests for the constrained Docker-based AutoDock Vina executor."""

from types import SimpleNamespace

import pytest

from openresearch.contracts.docking import DockingRequest
from openresearch.docking.vina import (
    AutoDockVinaDockerExecutor,
    DockingConfigurationError,
    DockingExecutionError,
)


def valid_request() -> DockingRequest:
    return DockingRequest(
        justification=(
            "The receptor and ligand have a defensible binding-site hypothesis and "
            "both inputs were prepared and reviewed for this exploratory docking run."
        ),
        receptor_filename="receptor.pdbqt",
        ligand_filename="ligand.pdbqt",
        center_x=0,
        center_y=1,
        center_z=2,
        size_x=20,
        size_y=20,
        size_z=20,
        cpu_count=2,
    )


def test_requires_image_pinned_by_digest() -> None:
    with pytest.raises(DockingConfigurationError, match="pinned by SHA-256"):
        AutoDockVinaDockerExecutor(
            image="autodock/vina:latest",
            docker_executable="docker",
        )


def test_safe_input_rejects_path_traversal(tmp_path) -> None:
    executor = AutoDockVinaDockerExecutor(
        image="autodock/vina@sha256:" + "a" * 64,
        docker_executable="docker",
    )
    with pytest.raises(ValueError, match="directly inside"):
        executor._safe_child(tmp_path, "../outside.pdbqt")


def test_docking_invocation_is_fixed_and_no_network(tmp_path, monkeypatch) -> None:
    input_dir = tmp_path / "inputs"
    output_dir = tmp_path / "outputs"
    input_dir.mkdir()
    output_dir.mkdir()
    (input_dir / "receptor.pdbqt").write_text("ATOM receptor", encoding="utf-8")
    (input_dir / "ligand.pdbqt").write_text("ATOM ligand", encoding="utf-8")
    executor = AutoDockVinaDockerExecutor(
        image="autodock/vina@sha256:" + "a" * 64,
        docker_executable="docker",
    )
    captured: dict = {}

    def fake_run(arguments, **kwargs):
        captured["arguments"] = arguments
        captured["kwargs"] = kwargs
        (output_dir / "docked_poses.pdbqt").write_text("MODEL 1\nENDMDL\n", encoding="utf-8")
        (output_dir / "vina.log").write_text("  1       -7.6      0.0      0.0\n", encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("openresearch.docking.vina.subprocess.run", fake_run)
    result = executor.run(valid_request(), input_dir=input_dir, output_dir=output_dir)

    args = captured["arguments"]
    assert "--network=none" in args
    assert "--read-only" in args
    assert "--cap-drop=ALL" in args
    assert "--security-opt=no-new-privileges" in args
    assert "--cpus=2" in args
    assert f"--user={__import__('os').getuid()}:{__import__('os').getgid()}" in args
    assert captured["kwargs"]["shell"] is False
    assert result.best_affinity_kcal_mol == -7.6
    assert result.output_filename == "docked_poses.pdbqt"
    assert "not measured" in result.scientific_caveat


def test_rejects_vina_output_without_atom_records(tmp_path, monkeypatch) -> None:
    input_dir = tmp_path / "inputs"
    output_dir = tmp_path / "outputs"
    input_dir.mkdir()
    output_dir.mkdir()
    (input_dir / "receptor.pdbqt").write_text("ATOM receptor", encoding="utf-8")
    (input_dir / "ligand.pdbqt").write_text("ATOM ligand", encoding="utf-8")
    executor = AutoDockVinaDockerExecutor(
        image="autodock/vina@sha256:" + "a" * 64,
        docker_executable="docker",
    )

    def fake_run(arguments, **kwargs):
        pose_text = (
            "MODEL 1\\n"
            "ATOM      1  C   LIG A   1       1.000   2.000   3.000  1.00  0.00     0.000 C\\n"
            "ENDMDL\\n"
        )
        (output_dir / "docked_poses.pdbqt").write_text(pose_text, encoding="utf-8")
        (output_dir / "vina.log").write_text(
            "  1       -7.6      0.0      0.0\\n", encoding="utf-8"
        )
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("openresearch.docking.vina.subprocess.run", fake_run)
    with pytest.raises(DockingExecutionError, match="no parseable atom records"):
        executor.run(valid_request(), input_dir=input_dir, output_dir=output_dir)


def test_rejects_vina_output_without_best_score(tmp_path, monkeypatch) -> None:
    input_dir = tmp_path / "inputs"
    output_dir = tmp_path / "outputs"
    input_dir.mkdir()
    output_dir.mkdir()
    (input_dir / "receptor.pdbqt").write_text("ATOM receptor", encoding="utf-8")
    (input_dir / "ligand.pdbqt").write_text("ATOM ligand", encoding="utf-8")
    executor = AutoDockVinaDockerExecutor(
        image="autodock/vina@sha256:" + "a" * 64,
        docker_executable="docker",
    )

    def fake_run(arguments, **kwargs):
        (output_dir / "docked_poses.pdbqt").write_text(
            (
                "MODEL 1\\n"
                "ATOM      1  C   LIG A   1       1.000   2.000   3.000  1.00  0.00     0.000 C\\n"
                "ENDMDL\\n"
            ),
            encoding="utf-8",
        )
        (output_dir / "vina.log").write_text(
            "Vina completed without score output\\n", encoding="utf-8"
        )
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("openresearch.docking.vina.subprocess.run", fake_run)
    with pytest.raises(DockingExecutionError, match="parseable best-pose score"):
        executor.run(valid_request(), input_dir=input_dir, output_dir=output_dir)
