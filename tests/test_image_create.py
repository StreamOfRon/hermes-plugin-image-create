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


# --- Task 6: Tests for _save_base64_image and _upscale_image ---


def valid_png_data_url():
    # Minimal 1x1 black PNG base64 data URL
    return (
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVQ"
        "ImWNgYAAAAAMAAWgmWQ0AAAAAElFTkSuQmCC"
    )


def make_png_bytes(size=(10, 10), color=(0, 0, 0)):
    try:
        from PIL import Image
        import io

        img = Image.new("RGB", size, color)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        import pytest
        pytest.skip("Pillow not available for building in-memory images")


def test_save_base64_succeeds_and_handles_invalid(tmp_path):
    import importlib
    import plugin.tools as tools_mod
    importlib.reload(tools_mod)

    save_fn = getattr(tools_mod, "_save_base64_image", None)
    assert save_fn is not None, "_save_base64_image not implemented yet"

    outdir = tmp_path / "out"
    data_url = valid_png_data_url()

    # should create directory and return a path
    result = save_fn(data_url, outdir)
    assert result is not None
    p = Path(result)
    # result may be relative; ensure file exists under outdir
    saved = outdir / p
    assert saved.exists()
    assert saved.suffix == ".png"

    # invalid base64 should return None
    assert save_fn("data:image/png;base64,not-base64!", outdir) is None


def test_upscale_image_download_and_missing_pillow(tmp_path, monkeypatch):
    import importlib
    import plugin.tools as tools_mod
    importlib.reload(tools_mod)

    up_fn = getattr(tools_mod, "_upscale_image", None)
    assert up_fn is not None, "_upscale_image not implemented yet"

    outdir = tmp_path / "scaled"

    # Prepare a small PNG (5x5) served by fake requests.get
    png_bytes = make_png_bytes(size=(5, 5))

    class FakeResp:
        def __init__(self, content, status_code=200):
            self.content = content
            self.status_code = status_code

        def raise_for_status(self):
            if not (200 <= self.status_code < 300):
                raise Exception("bad response")

    def fake_get(url, timeout=30):
        return FakeResp(png_bytes)

    import requests
    monkeypatch.setattr(requests, 'get', fake_get, raising=False)

    # Upscale to larger size -> should save and return path
    res = up_fn("https://img.example/1.png", max_width=100, max_height=100, output_dir=outdir)
    assert res is not None
    saved = outdir / Path(res)
    assert saved.exists()
    assert saved.suffix == ".png"

    # When image already >= target size, function should return None.
    # Make fake_get return a large image
    large_png = make_png_bytes(size=(200, 200))

    def fake_get_large(url, timeout=30):
        return FakeResp(large_png)

    monkeypatch.setattr(requests, 'get', fake_get_large, raising=False)
    assert up_fn("https://img.example/large.png", max_width=100, max_height=100, output_dir=outdir) is None

    # Simulate download failure
    def fake_get_fail(url, timeout=30):
        raise Exception("network")

    monkeypatch.setattr(requests, 'get', fake_get_fail, raising=False)
    assert up_fn("https://img.example/bad.png", max_width=100, max_height=100, output_dir=outdir) is None

    # Simulate missing Pillow by removing PIL from sys.modules
    import sys

    orig_pil = sys.modules.pop("PIL", None)
    orig_pil_image = sys.modules.pop("PIL.Image", None)
    try:
        assert up_fn("https://img.example/1.png", max_width=100, max_height=100, output_dir=outdir) is None
    finally:
        if orig_pil is not None:
            sys.modules["PIL"] = orig_pil
        if orig_pil_image is not None:
            sys.modules["PIL.Image"] = orig_pil_image
