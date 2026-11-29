from __future__ import annotations


class PipelineError(Exception):
    """Base error for CerebroFlow Golden Repository pipeline failures."""


class ConfigError(PipelineError):
    """Raised when repository or plugin configuration is invalid."""


class NetworkError(PipelineError):
    """Raised when remote transport or retries fail."""


class VerificationError(PipelineError):
    """Raised when cryptographic digests or signatures fail verification."""


class SchemaError(PipelineError):
    """Raised when payload or manifest validation fails."""


class DeploymentError(PipelineError):
    """Raised when downstream export or deployment steps fail."""
