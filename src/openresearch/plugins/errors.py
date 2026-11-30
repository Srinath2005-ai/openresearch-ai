"""Exceptions raised by the trusted built-in plugin framework."""


class PluginError(Exception):
    """Base class for plugin framework errors."""


class PluginManifestError(PluginError):
    """A plugin manifest is malformed or fails schema validation."""


class DuplicatePluginError(PluginError):
    """A plugin identifier is already registered."""


class PluginDependencyError(PluginError):
    """A plugin dependency cannot be satisfied."""


class PluginCompatibilityError(PluginError):
    """A plugin is incompatible with the current core or API version."""


class PluginRegistrationError(PluginError):
    """A plugin made an invalid or duplicate registration."""
