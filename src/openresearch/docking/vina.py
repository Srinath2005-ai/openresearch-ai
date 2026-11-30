"""Constrained AutoDock Vina execution using a pinned Docker image."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from openresearch.contracts.docking import DockingRequest, DockingResult


class DockingConfigurationError(ValueError):
    """Raised when the required container runtime or pinned Vina image is unavailable."""


class DockingExecutionError(RuntimeError):
    """Raised when an isolated docking task fails."""


_SCORE_PATTERN = re.compile(r"^\s*1\s+(-?\d+(?:\.\d+)?)\s+", re.MULTILINE)


class AutoDockVinaDockerExecutor:
    """Run the fixed Vina executable in a hardened, network-isolated container.

    The API process never executes a model-supplied command. Input paths are reduced
    to simple filenames, the image must be pinned by digest, and the container has
    no network, no Linux capabilities, a read-only root filesystem, CPU/memory/PID
    bounds, and separate read-only-input/read-write-output mounts.
    """

    def __init__(
        self,
        *,
        image: str | None = None,
        docker_executable: str | None = None,
    ) -> None:
        self._image = (image or os.getenv("OPENRESEARCH_VINA_DOCKER_IMAGE", "")).strip()
        self._docker = docker_executable or shutil.which("docker") or ""
        if not self._docker:
            raise DockingConfigurationError("Docker executable was not found")
        if not re.fullmatch(r"[A-Za-z0-9./:_-]+@sha256:[a-f0-9]{64}", self._image):
            raise DockingConfigurationError(
                "OPENRESEARCH_VINA_DOCKER_IMAGE must be an image reference pinned by SHA-256 digest"
            )

    @staticmethod
    def _safe_child(root: Path, filename: str) -> Path:
        path = (root / filename).resolve()
        if path.parent != root.resolve():
            raise ValueError("Docking inputs must be files directly inside the input directory")
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Docking input is missing or empty: {filename}")
        if path.stat().st_size > 100 * 1024 * 1024:
            raise ValueError("Each docking input must be no larger than 100 MB")
        return path

    def run(
        self,
        request: DockingRequest,
        *,
        input_dir: str | Path,
        output_dir: str | Path,
    ) -> DockingResult:
        """Run Vina with only validated receptor/ligand/grid arguments."""
        inputs = Path(input_dir).expanduser().resolve()
        outputs = Path(output_dir).expanduser().resolve()
        if not inputs.is_dir():
            raise ValueError("Docking input directory does not exist")
        outputs.mkdir(parents=True, exist_ok=True)
        receptor = self._safe_child(inputs, request.receptor_filename)
        ligand = self._safe_child(inputs, request.ligand_filename)
        if receptor.resolve() == ligand.resolve():
            raise ValueError("Receptor and ligand must be different files")

        output_filename = "docked_poses.pdbqt"
        log_filename = "vina.log"
        container_args = [
            self._docker,
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=128",
            "--memory=4g",
            f"--cpus={request.cpu_count}",
            "--ulimit=nofile=1024:1024",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=256m",
            f"--user={os.getuid()}:{os.getgid()}",
            "--mount",
            f"type=bind,source={inputs},target=/inputs,readonly",
            "--mount",
            f"type=bind,source={outputs},target=/outputs",
            "--workdir=/outputs",
            "--entrypoint=vina",
            self._image,
            "--receptor",
            f"/inputs/{request.receptor_filename}",
            "--ligand",
            f"/inputs/{request.ligand_filename}",
            "--center_x",
            str(request.center_x),
            "--center_y",
            str(request.center_y),
            "--center_z",
            str(request.center_z),
            "--size_x",
            str(request.size_x),
            "--size_y",
            str(request.size_y),
            "--size_z",
            str(request.size_z),
            "--exhaustiveness",
            str(request.exhaustiveness),
            "--num_modes",
            str(request.num_modes),
            "--cpu",
            str(request.cpu_count),
            "--out",
            f"/outputs/{output_filename}",
            "--log",
            f"/outputs/{log_filename}",
        ]
        started = time.monotonic()
        try:
            process = subprocess.run(
                container_args,
                check=False,
                capture_output=True,
                text=True,
                timeout=request.timeout_seconds,
                shell=False,
                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"},
            )
        except subprocess.TimeoutExpired as exc:
            raise DockingExecutionError(
                f"AutoDock Vina exceeded the {request.timeout_seconds}-second timeout"
            ) from exc
        except OSError as exc:
            raise DockingExecutionError(f"Could not start Docker: {exc}") from exc
        elapsed = time.monotonic() - started
        if process.returncode != 0:
            detail = (process.stderr or process.stdout or "No container output")[-4_000:]
            raise DockingExecutionError(
                f"Vina container exited with status {process.returncode}: {detail}"
            )
        output_path = outputs / output_filename
        log_path = outputs / log_filename
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise DockingExecutionError("Vina completed without creating a non-empty pose file")
        if output_path.stat().st_size > 100 * 1024 * 1024:
            raise DockingExecutionError("Vina pose output exceeded the 100 MB validation limit")
        if not log_path.is_file() or log_path.stat().st_size == 0:
            raise DockingExecutionError("Vina completed without creating a non-empty log file")
        if log_path.stat().st_size > 10 * 1024 * 1024:
            raise DockingExecutionError("Vina log exceeded the 10 MB validation limit")
        pose_text = output_path.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^(?:ATOM\\s+|HETATM\\s+)", pose_text, re.MULTILINE):
            raise DockingExecutionError("Vina pose output contains no parseable atom records")
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
        match = _SCORE_PATTERN.search(log_text + "\n" + process.stdout)
        if match is None:
            raise DockingExecutionError(
                "Vina completed but did not report a parseable best-pose score"
            )
        best_score = float(match.group(1))
        return DockingResult(
            receptor_filename=request.receptor_filename,
            ligand_filename=request.ligand_filename,
            output_filename=output_filename,
            log_filename=log_filename,
            best_affinity_kcal_mol=best_score,
            exhaustiveness=request.exhaustiveness,
            cpu_count=request.cpu_count,
            elapsed_seconds=elapsed,
            container_image=self._image,
        )
