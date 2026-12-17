"""Multi-cloud provider adapters."""

from app.providers.registry import ADAPTER_REGISTRY, get_adapter

__all__ = ["ADAPTER_REGISTRY", "get_adapter"]
