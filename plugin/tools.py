"""Tool handler implementations for the example plugin.

Each handler must follow the contract:
    def handler(args: dict, **kwargs) -> str

- `args` is a dict of parsed input parameters
- Must return a JSON-encoded string (use json.dumps)
- Must not raise exceptions; catch and return error JSON instead
- Accept **kwargs for forward compatibility
"""

import json


def example_tool_handler(args: dict, **kwargs) -> str:
    """Example tool handler that processes a message.

    Args:
        args: Dict with keys matching the schema parameters.
        **kwargs: Additional context (e.g., plugin context, logger).

    Returns:
        JSON-encoded string with the result or error.
    """
    try:
        message = args.get("message", "")
        verbose = args.get("verbose", False)

        result = {
            "status": "success",
            "message": message,
            "length": len(message),
        }

        if verbose:
            result["details"] = {
                "processed_by": "example_tool",
                "kwargs_keys": list(kwargs.keys()),
            }

        return json.dumps(result)

    except Exception as e:
        return json.dumps({
            "status": "error",
            "error": str(e),
        })


import os
import importlib


def _load_config() -> dict:
    """Load hermes_cli.config and return the `image_create` section.

    Returns empty dict on ImportError, any exception from load_config,
    or when the key is missing.
    """
    try:
        # import via import_module so tests can monkeypatch importlib.import_module
        cfgmod = importlib.import_module("hermes_cli.config")
    except ImportError:
        return {}
    try:
        loaded = cfgmod.load_config()
    except Exception:
        return {}

    if not isinstance(loaded, dict):
        return {}

    return loaded.get("image_create", {}) or {}


def _resolve_provider(config: dict) -> dict:
    """Resolve provider settings from config and environment.

    Returns a dict with keys: provider, model, base_url, api_key
    """
    # defaults
    default_provider = "openrouter"
    default_model = "flux.2-klein-4b"
    default_openrouter_base = "https://openrouter.ai/api/v1"

    provider = (config or {}).get("provider")
    if not provider:
        provider = default_provider

    provider = str(provider) if provider is not None else default_provider

    # normalize invalid provider -> fallback to openrouter
    if not provider:
        provider = default_provider

    result = {"provider": provider, "model": None, "base_url": None, "api_key": None}

    # model: config override else default
    result["model"] = (config or {}).get("model") or default_model

    if provider == "openrouter":
        result["base_url"] = default_openrouter_base
        result["api_key"] = os.environ.get("OPENROUTER_API_KEY")
    else:
        # custom provider: api key from IMAGE_GEN_API_KEY env, unless config provides one
        result["api_key"] = (config or {}).get("api_key") or os.environ.get("IMAGE_GEN_API_KEY")
        # base_url: config override, else IMAGE_GEN_BASE_URL env, else None
        result["base_url"] = (config or {}).get("base_url") or os.environ.get("IMAGE_GEN_BASE_URL")

    return result
