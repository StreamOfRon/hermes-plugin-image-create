import os
import json
import pytest


def test__load_config_returns_image_create_section(monkeypatch):
    """_load_config should return the image_create key from hermes_cli.config.load_config()
    when that function returns a dict containing image_create.
    """
    fake = {"image_create": {"provider": "custom"}}

    class FakeModule:
        @staticmethod
        def load_config():
            return fake

    import sys
    monkeypatch.setitem(sys.modules, "hermes_cli.config", FakeModule())

    from plugin.tools import _load_config

    assert _load_config() == fake["image_create"]


def test__load_config_importerror(monkeypatch):
    """If importing hermes_cli.config raises ImportError, return {}"""
    import sys

    # Ensure importing hermes_cli.config will raise ImportError
    monkeypatch.setitem(sys.modules, "hermes_cli.config", None)
    monkeypatch.setattr("importlib.import_module", lambda name: (_ for _ in ()).throw(ImportError()))

    from plugin.tools import _load_config

    assert _load_config() == {}


def test__load_config_generic_exception(monkeypatch):
    """If hermes_cli.config.load_config raises any exception, return {}"""
    class FakeModule:
        @staticmethod
        def load_config():
            raise RuntimeError("boom")

    import sys

    monkeypatch.setitem(sys.modules, "hermes_cli.config", FakeModule())

    from plugin.tools import _load_config

    assert _load_config() == {}


def test__load_config_missing_key(monkeypatch):
    """If load_config returns no image_create key, return {}"""
    class FakeModule:
        @staticmethod
        def load_config():
            return {"other": 1}

    import sys

    monkeypatch.setitem(sys.modules, "hermes_cli.config", FakeModule())

    from plugin.tools import _load_config

    assert _load_config() == {}


def test__resolve_provider_defaults_and_env(monkeypatch):
    """Tests for _resolve_provider behavior with defaults and env vars."""
    from plugin.tools import _resolve_provider

    # Empty config -> defaults and read env
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert _resolve_provider({})["provider"] == "openrouter"
    assert _resolve_provider({})["model"] == "flux.2-klein-4b"
    assert _resolve_provider({})["base_url"] == "https://openrouter.ai/api/v1"
    assert _resolve_provider({})["api_key"] == "or-key"

    # custom provider using IMAGE_GEN_API_KEY and IMAGE_GEN_BASE_URL
    monkeypatch.delenv("IMAGE_GEN_API_KEY", raising=False)
    monkeypatch.delenv("IMAGE_GEN_BASE_URL", raising=False)
    monkeypatch.setenv("IMAGE_GEN_API_KEY", "custom-key")
    monkeypatch.setenv("IMAGE_GEN_BASE_URL", "https://example.com/api")

    cfg = {"provider": "custom"}
    resolved = _resolve_provider(cfg)
    assert resolved["provider"] == "custom"
    assert resolved["api_key"] == "custom-key"
    assert resolved["base_url"] == "https://example.com/api"
    # custom model defaults to flux.2-klein-4b
    assert resolved.get("model") == "flux.2-klein-4b"

    # overrides in config
    cfg2 = {"provider": "custom", "model": "m1", "base_url": "https://x/"}
    resolved2 = _resolve_provider(cfg2)
    assert resolved2["model"] == "m1"
    assert resolved2["base_url"] == "https://x/"

    # invalid provider falls back (checked in separate test)


def test__resolve_provider_invalid_provider(monkeypatch):
    from plugin.tools import _resolve_provider

    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    resolved = _resolve_provider({"provider": ""})
    assert resolved["provider"] == "openrouter"
    assert resolved["base_url"] == "https://openrouter.ai/api/v1"
    assert resolved["api_key"] == "or-key"

def test__resolve_provider_fallback_none_provider(monkeypatch):
    from plugin.tools import _resolve_provider

    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    resolved = _resolve_provider({"provider": None})
    assert resolved["provider"] == "openrouter"
    assert resolved["base_url"] == "https://openrouter.ai/api/v1"


def test__resolve_provider_empty_config_falls_back(monkeypatch):
    from plugin.tools import _resolve_provider

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    resolved = _resolve_provider({})
    assert resolved["provider"] == "openrouter"
    assert resolved["api_key"] is None
