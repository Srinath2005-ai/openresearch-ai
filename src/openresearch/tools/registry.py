"""In-memory allowlist registry for versioned scientific tools."""

from openresearch.tools.base import ScientificTool


class DuplicateToolError(ValueError):
    """Raised when an identical tool ID/version is registered twice."""


class ToolNotFoundError(LookupError):
    """Raised when a tool ID is not registered."""


class ToolVersionNotFoundError(LookupError):
    """Raised when the requested version of a registered tool is unavailable."""


class ToolRegistry:
    """Explicit allowlist of tool implementations available to the executor."""

    def __init__(self) -> None:
        self._tools: dict[tuple[str, str], ScientificTool] = {}

    def register(self, tool: ScientificTool) -> None:
        spec = tool.spec
        key = (spec.tool_id, spec.version)
        if key in self._tools:
            raise DuplicateToolError(
                f"Tool {spec.tool_id!r} version {spec.version!r} is already registered"
            )
        self._tools[key] = tool

    def get(self, tool_id: str, version: str) -> ScientificTool:
        key = (tool_id, version)
        try:
            return self._tools[key]
        except KeyError as exc:
            if any(registered_id == tool_id for registered_id, _ in self._tools):
                raise ToolVersionNotFoundError(
                    f"Tool {tool_id!r} has no registered version {version!r}"
                ) from exc
            raise ToolNotFoundError(f"Tool {tool_id!r} is not registered") from exc

    def list_specs(self) -> tuple:
        """Return registered metadata without exposing mutable registry state."""
        return tuple(tool.spec for tool in self._tools.values())

    def __len__(self) -> int:
        return len(self._tools)
