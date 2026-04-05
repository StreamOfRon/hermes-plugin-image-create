# image_create Plugin Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate the `image_create` tool from hermes-agent core into a standalone Hermes plugin with OpenRouter-first defaults and proper endpoint control.

**Architecture:** Port `tools/image_tool.py` logic into the plugin's `tools.py` and `schemas.py`, using the plugin registration pattern (`ctx.register_tool()`). The plugin reads its own `image_create` config section from `~/.hermes/config.yaml`.

**Tech Stack:** Python 3.11+, openai SDK, Pillow, requests, pytest, PyYAML

---

### Task 1: Update Schema Definitions

**Files:**
- Modify: `plugin/schemas.py` — replace entire contents
- Test: `tests/test_plugin.py` — update schema assertions

- [ ] **Step 1: Replace schema with IMAGE_CREATE_SCHEMA**

Replace all contents of `plugin/schemas.py`:

```python
"""Tool schema definitions for the image_create plugin.

Each schema follows the OpenAI function-calling format.
The schema name should match the entry in plugin.yaml provides_tools.
"""

IMAGE_CREATE_SCHEMA = {
    "name": "image_create",
    "description": (
        "Generate images from text prompts using OpenRouter or custom "
        "OpenAI-compatible endpoints. Returns a URL or local file path to "
        "the generated image. Display it using markdown: ![description](URL)"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": (
                    "Detailed text description of the image to generate. "
                    "Be specific and descriptive."
                ),
            },
            "aspect_ratio": {
                "type": "string",
                "enum": [
                    "square", "portrait", "landscape", "tall", "wide",
                    "standard", "classic", "cinematic", "panoramic", "ultrawide",
                ],
                "description": (
                    "Aspect ratio of the generated image. "
                    "square=1:1, portrait=2:3, landscape=3:2, tall=3:4, "
                    "standard=4:3, classic=4:5, wide=5:4, cinematic=9:16, "
                    "panoramic=16:9, ultrawide=21:9."
                ),
                "default": "square",
            },
            "size": {
                "type": "string",
                "description": (
                    "Override the image size (e.g. '1024x1024'). "
                    "If not provided, size is derived from aspect_ratio."
                ),
            },
            "quality": {
                "type": "string",
                "enum": ["standard", "hd"],
                "description": (
                    "Image quality. 'standard' is faster, 'hd' is higher detail."
                ),
                "default": "standard",
            },
        },
        "required": ["prompt"],
    },
}
```

- [ ] **Step 2: Update test_plugin.py schema references**

Replace all `EXAMPLE_TOOL_SCHEMA` references in `tests/test_plugin.py` with `IMAGE_CREATE_SCHEMA`:

In `TestPluginYaml.test_tool_names_match_schema`:
```python
from plugin.schemas import IMAGE_CREATE_SCHEMA

for tool_name in manifest["provides_tools"]:
    assert IMAGE_CREATE_SCHEMA["name"] == tool_name
```

In `TestToolSchemas` class, replace all `EXAMPLE_TOOL_SCHEMA` with `IMAGE_CREATE_SCHEMA`:
```python
class TestToolSchemas:
    def test_schema_has_name(self):
        from plugin.schemas import IMAGE_CREATE_SCHEMA
        assert "name" in IMAGE_CREATE_SCHEMA
        assert isinstance(IMAGE_CREATE_SCHEMA["name"], str)

    def test_schema_has_description(self):
        from plugin.schemas import IMAGE_CREATE_SCHEMA
        assert "description" in IMAGE_CREATE_SCHEMA

    def test_schema_has_parameters(self):
        from plugin.schemas import IMAGE_CREATE_SCHEMA
        assert "parameters" in IMAGE_CREATE_SCHEMA
        assert "type" in IMAGE_CREATE_SCHEMA["parameters"]
        assert "properties" in IMAGE_CREATE_SCHEMA["parameters"]

    def test_required_fields_are_strings(self):
        from plugin.schemas import IMAGE_CREATE_SCHEMA
        for field in IMAGE_CREATE_SCHEMA["parameters"].get("required", []):
            assert field in IMAGE_CREATE_SCHEMA["parameters"]["properties"]
```

- [ ] **Step 3: Run tests to verify**

```bash
python -m pytest tests/test_plugin.py -v
```

Expected: All tests pass.

- [ ] **Step 4: Commit**

```bash
git add plugin/schemas.py tests/test_plugin.py
git commit -m "feat: replace example schema with IMAGE_CREATE_SCHEMA"
```

---

### Task 2: Write Tests for Config Loading and Provider Resolution

**Files:**
- Create: `tests/test_image_create.py`
- Modify: `plugin/tools.py` — add `_load_config()` and `_resolve_provider()` (tests first)

- [ ] **Step 1: Write tests for config loading**

Create `tests/test_image_create.py`:

```python
"""Tests for the image_create plugin tool module."""

import io
import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

MOCK_IMAGE_URL = "https://example.com/generated-image.png"
MOCK_BASE64_IMAGE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


def _make_pil_image(width=1024, height=1024):
    """Create a minimal PIL Image for testing."""
    from PIL import Image
    return Image.new("RGB", (width, height), color="red")


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

class TestLoadConfig:
    def test_returns_image_create_section(self):
        from plugin.tools import _load_config
        with patch("hermes_cli.config.load_config") as mock_load:
            mock_load.return_value = {
                "image_create": {"provider": "openrouter", "model": "flux.2-klein-4b"},
                "other_key": "value",
            }
            result = _load_config()
            assert result == {"provider": "openrouter", "model": "flux.2-klein-4b"}

    def test_returns_empty_dict_on_import_error(self):
        from plugin.tools import _load_config
        with patch("hermes_cli.config.load_config", side_effect=ImportError):
            result = _load_config()
            assert result == {}

    def test_returns_empty_dict_on_exception(self):
        from plugin.tools import _load_config
        with patch("hermes_cli.config.load_config", side_effect=Exception("boom")):
            result = _load_config()
            assert result == {}

    def test_returns_empty_dict_if_key_missing(self):
        from plugin.tools import _load_config
        with patch("hermes_cli.config.load_config") as mock_load:
            mock_load.return_value = {"other_key": "value"}
            result = _load_config()
            assert result == {}
```

- [ ] **Step 2: Write tests for provider resolution**

Append to `tests/test_image_create.py`:

```python
# ---------------------------------------------------------------------------
# Provider resolution
# ---------------------------------------------------------------------------

class TestResolveProvider:
    def test_openrouter_defaults(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        result = _resolve_provider({"provider": "openrouter"})
        assert result["provider"] == "openrouter"
        assert result["api_key"] == "sk-or-test"
        assert result["base_url"] == "https://openrouter.ai/api/v1"
        assert result["model"] == "flux.2-klein-4b"
        assert result["is_openrouter"] is True

    def test_custom_defaults(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("IMAGE_GEN_API_KEY", "custom-key")
        monkeypatch.setenv("IMAGE_GEN_BASE_URL", "http://localhost:8080/v1")
        result = _resolve_provider({"provider": "custom"})
        assert result["provider"] == "custom"
        assert result["api_key"] == "custom-key"
        assert result["base_url"] == "http://localhost:8080/v1"
        assert result["model"] == "flux.2-klein-4b"
        assert result["is_openrouter"] is False

    def test_custom_with_config_overrides(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("IMAGE_GEN_API_KEY", "custom-key")
        config = {
            "provider": "custom",
            "model": "my-custom-model",
            "base_url": "http://my-server/v1",
        }
        result = _resolve_provider(config)
        assert result["model"] == "my-custom-model"
        assert result["base_url"] == "http://my-server/v1"

    def test_invalid_provider_falls_back_to_openrouter(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        result = _resolve_provider({"provider": "invalid"})
        assert result["provider"] == "openrouter"

    def test_config_model_overrides_default(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        result = _resolve_provider({"provider": "openrouter", "model": "flux.2-pro"})
        assert result["model"] == "flux.2-pro"

    def test_empty_api_key(self):
        from plugin.tools import _resolve_provider
        result = _resolve_provider({"provider": "openrouter"})
        assert result["api_key"] == ""

    def test_none_provider_falls_back(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        result = _resolve_provider({"provider": None})
        assert result["provider"] == "openrouter"

    def test_empty_config(self, monkeypatch):
        from plugin.tools import _resolve_provider
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        result = _resolve_provider({})
        assert result["provider"] == "openrouter"
        assert result["api_key"] == "sk-or-test"
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
python -m pytest tests/test_image_create.py -v
```

Expected: FAIL — `plugin.tools` doesn't have `_load_config` or `_resolve_provider` yet.

- [ ] **Step 4: Commit tests only**

```bash
git add tests/test_image_create.py
git commit -m "test: add config loading and provider resolution tests"
```

---

### Task 3: Implement Config Loading and Provider Resolution

**Files:**
- Modify: `plugin/tools.py` — replace contents with image_create implementation

- [ ] **Step 1: Replace plugin/tools.py with config loading and provider resolution**

Replace all contents of `plugin/tools.py`:

```python
"""Tool handler implementations for the image_create plugin.

Generate images using OpenRouter or custom OpenAI-compatible endpoints.

Each handler follows the contract:
    def handler(args: dict, **kwargs) -> str

- `args` is a dict of parsed input parameters
- Must return a JSON-encoded string (use json.dumps)
- Must not raise exceptions; catch and return error JSON instead
- Accept **kwargs for forward compatibility
"""

import base64
import io
import json
import logging
import os
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------
DEFAULT_PROVIDER = "openrouter"
DEFAULT_MODEL = "flux.2-klein-4b"

API_KEY_ENV_MAP = {
    "openrouter": "OPENROUTER_API_KEY",
    "custom": "IMAGE_GEN_API_KEY",
}

BASE_URL_MAP = {
    "openrouter": "https://openrouter.ai/api/v1",
    "custom": None,
}

# User-facing aspect ratio names → OpenRouter ratios
ASPECT_RATIO_TO_OPENROUTER_RATIO = {
    "square": "1:1",
    "portrait": "2:3",
    "landscape": "3:2",
    "tall": "3:4",
    "standard": "4:3",
    "classic": "4:5",
    "wide": "5:4",
    "cinematic": "9:16",
    "panoramic": "16:9",
    "ultrawide": "21:9",
}

# User-facing aspect ratio names → pixel sizes (for custom/OpenAI-compatible)
ASPECT_RATIO_TO_SIZE = {
    "square": "1024x1024",
    "portrait": "832x1248",
    "landscape": "1248x832",
    "tall": "864x1184",
    "standard": "1184x864",
    "classic": "896x1152",
    "wide": "1152x896",
    "cinematic": "768x1344",
    "panoramic": "1344x768",
    "ultrawide": "1536x672",
}

VALID_ASPECT_RATIOS = list(ASPECT_RATIO_TO_SIZE.keys())
VALID_QUALITIES = ("standard", "hd")

# Quality → OpenRouter image_size mapping
QUALITY_TO_IMAGE_SIZE = {
    "standard": "1K",
    "hd": "2K",
}


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------
def _load_config() -> dict:
    """Load image_create configuration from ~/.hermes/config.yaml."""
    try:
        from hermes_cli.config import load_config
        return load_config().get("image_create", {})
    except (ImportError, Exception) as e:
        logger.debug("Failed to load image_create config: %s", e)
        return {}


# ---------------------------------------------------------------------------
# Provider resolution
# ---------------------------------------------------------------------------
def _resolve_provider(config: dict) -> dict:
    """Resolve provider settings.

    Args:
        config: The image_create config dict.

    Returns:
        dict with keys: provider, api_key, base_url, model, is_openrouter
    """
    provider = (config.get("provider") or DEFAULT_PROVIDER).lower().strip()
    if provider not in API_KEY_ENV_MAP:
        provider = DEFAULT_PROVIDER

    env_var = API_KEY_ENV_MAP[provider]
    api_key = os.getenv(env_var, "")

    # Base URL: config override > env var > provider default
    base_url = config.get("base_url") or ""
    if not base_url and provider == "custom":
        base_url = os.getenv("IMAGE_GEN_BASE_URL", "")
    if not base_url:
        base_url = BASE_URL_MAP.get(provider)

    # Model: config override > provider default
    model = config.get("model") or ""
    if not model:
        model = DEFAULT_MODEL

    is_openrouter = provider == "openrouter"

    return {
        "provider": provider,
        "api_key": api_key,
        "base_url": base_url or None,
        "model": model,
        "is_openrouter": is_openrouter,
    }
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
python -m pytest tests/test_image_create.py::TestLoadConfig tests/test_image_create.py::TestResolveProvider -v
```

Expected: All pass.

- [ ] **Step 3: Commit**

```bash
git add plugin/tools.py
git commit -m "feat: add config loading and provider resolution for image_create"
```

---

### Task 4: Write Tests for Image Generation Functions

**Files:**
- Modify: `tests/test_image_create.py` — add generation tests

- [ ] **Step 1: Add tests for OpenRouter image generation**

Append to `tests/test_image_create.py`:

```python
# ---------------------------------------------------------------------------
# OpenRouter image generation (chat completions API)
# ---------------------------------------------------------------------------

class TestGenerateImageOpenRouter:
    def test_calls_chat_completions_with_correct_params(self):
        from plugin.tools import _generate_image_openrouter

        mock_message = MagicMock()
        mock_message.images = [
            MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))
        ]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client) as mock_openai:
            url = _generate_image_openrouter(
                prompt="a cat",
                model="flux.2-klein-4b",
                api_key="sk-or-test",
                base_url="https://openrouter.ai/api/v1",
                aspect_ratio="square",
                quality="standard",
            )

        mock_openai.assert_called_once_with(
            api_key="sk-or-test",
            base_url="https://openrouter.ai/api/v1"
        )
        mock_client.chat.completions.create.assert_called_once_with(
            model="flux.2-klein-4b",
            messages=[{"role": "user", "content": "a cat"}],
            modalities=["image"],
            image_config={"aspect_ratio": "1:1", "image_size": "1K"},
            n=1,
        )
        assert url == MOCK_BASE64_IMAGE

    def test_hd_quality_maps_to_2k_size(self):
        from plugin.tools import _generate_image_openrouter

        mock_message = MagicMock()
        mock_message.images = [MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            _generate_image_openrouter(
                prompt="test",
                model="flux.2-klein-4b",
                api_key="sk-test",
                base_url="https://openrouter.ai/api/v1",
                aspect_ratio="landscape",
                quality="hd",
            )

        call_args = mock_client.chat.completions.create.call_args
        assert call_args.kwargs["image_config"]["aspect_ratio"] == "3:2"
        assert call_args.kwargs["image_config"]["image_size"] == "2K"

    def test_uses_modalities_image_only(self):
        """FLUX is image-only, so modalities must be ['image'] not ['image', 'text']."""
        from plugin.tools import _generate_image_openrouter

        mock_message = MagicMock()
        mock_message.images = [MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            _generate_image_openrouter(
                prompt="test",
                model="flux.2-klein-4b",
                api_key="sk-test",
                base_url="https://openrouter.ai/api/v1",
                aspect_ratio="square",
                quality="standard",
            )

        call_args = mock_client.chat.completions.create.call_args
        assert call_args.kwargs["modalities"] == ["image"]

    def test_raises_on_no_choices(self):
        from plugin.tools import _generate_image_openrouter

        mock_response = MagicMock()
        mock_response.choices = []

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with pytest.raises(ValueError, match="no choices"):
                _generate_image_openrouter(
                    prompt="test",
                    model="flux.2-klein-4b",
                    api_key="sk-test",
                    base_url="https://openrouter.ai/api/v1",
                    aspect_ratio="square",
                    quality="standard",
                )

    def test_raises_on_no_images(self):
        from plugin.tools import _generate_image_openrouter

        mock_message = MagicMock()
        mock_message.images = None
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with pytest.raises(ValueError, match="without images"):
                _generate_image_openrouter(
                    prompt="test",
                    model="flux.2-klein-4b",
                    api_key="sk-test",
                    base_url="https://openrouter.ai/api/v1",
                    aspect_ratio="square",
                    quality="standard",
                )
```

- [ ] **Step 2: Add tests for custom/OpenAI-compatible image generation**

Append to `tests/test_image_create.py`:

```python
# ---------------------------------------------------------------------------
# Custom/OpenAI-compatible image generation
# ---------------------------------------------------------------------------

def _make_mock_image_response(url=MOCK_IMAGE_URL):
    """Create a mock OpenAI image generation response."""
    mock_data = MagicMock()
    mock_data.url = url
    mock_response = MagicMock()
    mock_response.data = [mock_data]
    return mock_response


class TestGenerateImage:
    def test_calls_openai_with_correct_params(self):
        from plugin.tools import _generate_image
        mock_client = MagicMock()
        mock_client.images.generate.return_value = _make_mock_image_response()

        with patch("openai.OpenAI", return_value=mock_client) as mock_openai:
            url = _generate_image(
                prompt="a cat",
                model="flux.2-klein-4b",
                api_key="sk-test",
                base_url=None,
                size="1024x1024",
                quality="standard",
            )

        mock_openai.assert_called_once_with(api_key="sk-test", base_url=None)
        mock_client.images.generate.assert_called_once_with(
            model="flux.2-klein-4b",
            prompt="a cat",
            size="1024x1024",
            quality="standard",
            n=1,
        )
        assert url == MOCK_IMAGE_URL

    def test_passes_base_url(self):
        from plugin.tools import _generate_image
        mock_client = MagicMock()
        mock_client.images.generate.return_value = _make_mock_image_response()

        with patch("openai.OpenAI", return_value=mock_client) as mock_openai:
            _generate_image(
                prompt="test",
                model="test-model",
                api_key="key",
                base_url="http://localhost:8080/v1",
                size="1024x1024",
                quality="hd",
            )

        mock_openai.assert_called_once_with(
            api_key="key",
            base_url="http://localhost:8080/v1",
        )

    def test_raises_on_missing_url(self):
        from plugin.tools import _generate_image
        mock_data = MagicMock()
        mock_data.url = None
        mock_response = MagicMock()
        mock_response.data = [mock_data]
        mock_client = MagicMock()
        mock_client.images.generate.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with pytest.raises(ValueError, match="without a URL"):
                _generate_image(
                    prompt="test", model="m", api_key="k",
                    base_url=None, size="1024x1024", quality="standard",
                )
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
python -m pytest tests/test_image_create.py::TestGenerateImageOpenRouter tests/test_image_create.py::TestGenerateImage -v
```

Expected: FAIL — `_generate_image_openrouter` and `_generate_image` don't exist yet.

- [ ] **Step 4: Commit tests only**

```bash
git add tests/test_image_create.py
git commit -m "test: add image generation tests for OpenRouter and custom providers"
```

---

### Task 5: Implement Image Generation Functions

**Files:**
- Modify: `plugin/tools.py` — add `_generate_image()` and `_generate_image_openrouter()`

- [ ] **Step 1: Add image generation functions to tools.py**

Append to `plugin/tools.py` (after `_resolve_provider`):

```python
# ---------------------------------------------------------------------------
# Image generation
# ---------------------------------------------------------------------------
def _generate_image_openrouter(
    prompt: str,
    model: str,
    api_key: str,
    base_url: str,
    aspect_ratio: str,
    quality: str,
) -> str:
    """Generate an image via OpenRouter's chat completions API.

    Uses modalities=["image"] for image-only models like FLUX.
    Returns a base64 data URL.
    """
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url)

    openrouter_ratio = ASPECT_RATIO_TO_OPENROUTER_RATIO.get(aspect_ratio, "1:1")
    image_size = QUALITY_TO_IMAGE_SIZE.get(quality, "1K")

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        modalities=["image"],
        image_config={
            "aspect_ratio": openrouter_ratio,
            "image_size": image_size,
        },
        n=1,
    )

    if not response.choices:
        raise ValueError("API returned no choices in response")

    message = response.choices[0].message

    if message.images:
        return message.images[0].image_url.url

    raise ValueError("API returned response without images")


def _generate_image(
    prompt: str,
    model: str,
    api_key: str,
    base_url: Optional[str],
    size: str,
    quality: str,
) -> str:
    """Generate an image via the OpenAI images/generation API.

    Returns a remote URL.
    """
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url)
    response = client.images.generate(
        model=model,
        prompt=prompt,
        size=size,
        quality=quality,
        n=1,
    )
    url = response.data[0].url
    if not url:
        raise ValueError("API returned image without a URL")
    return url
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
python -m pytest tests/test_image_create.py::TestGenerateImageOpenRouter tests/test_image_create.py::TestGenerateImage -v
```

Expected: All pass.

- [ ] **Step 3: Commit**

```bash
git add plugin/tools.py
git commit -m "feat: add image generation functions for OpenRouter and custom providers"
```

---

### Task 6: Write Tests for Upscaling and Base64 Saving

**Files:**
- Modify: `tests/test_image_create.py` — add upscaling and base64 save tests

- [ ] **Step 1: Add upscaling tests**

Append to `tests/test_image_create.py`:

```python
# ---------------------------------------------------------------------------
# Upscaling
# ---------------------------------------------------------------------------

class TestUpscaleImage:
    def test_returns_none_when_already_at_target(self, tmp_path):
        from plugin.tools import _upscale_image
        img = _make_pil_image(width=2048, height=2048)
        buf = io.BytesIO()
        img.save(buf, format="PNG")

        mock_resp = MagicMock()
        mock_resp.content = buf.getvalue()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.get", return_value=mock_resp):
            result = _upscale_image(
                "http://example.com/img.png",
                max_width=2048,
                max_height=2048,
                output_dir=tmp_path,
            )
        assert result is None

    def test_upscales_smaller_image(self, tmp_path):
        from plugin.tools import _upscale_image
        img = _make_pil_image(width=512, height=512)
        buf = io.BytesIO()
        img.save(buf, format="PNG")

        mock_resp = MagicMock()
        mock_resp.content = buf.getvalue()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.get", return_value=mock_resp):
            result = _upscale_image(
                "http://example.com/img.png",
                max_width=2048,
                max_height=2048,
                output_dir=tmp_path,
            )

        assert result is not None
        assert result.endswith(".png")
        assert Path(result).exists()

    def test_returns_none_on_download_failure(self, tmp_path):
        from plugin.tools import _upscale_image
        with patch("requests.get", side_effect=Exception("download failed")):
            result = _upscale_image(
                "http://example.com/img.png",
                max_width=2048,
                max_height=2048,
                output_dir=tmp_path,
            )
        assert result is None

    def test_returns_none_when_pillow_missing(self, tmp_path):
        from plugin.tools import _upscale_image
        with patch.dict("sys.modules", {"PIL": None, "PIL.Image": None}):
            result = _upscale_image(
                "http://example.com/img.png",
                max_width=2048,
                max_height=2048,
                output_dir=tmp_path,
            )
        assert result is None

    def test_creates_output_directory(self, tmp_path):
        from plugin.tools import _upscale_image
        img = _make_pil_image(width=512, height=512)
        buf = io.BytesIO()
        img.save(buf, format="PNG")

        mock_resp = MagicMock()
        mock_resp.content = buf.getvalue()
        mock_resp.raise_for_status = MagicMock()

        output_dir = tmp_path / "nested" / "dir"
        with patch("requests.get", return_value=mock_resp):
            result = _upscale_image(
                "http://example.com/img.png",
                max_width=2048,
                max_height=2048,
                output_dir=output_dir,
            )

        assert result is not None
        assert output_dir.exists()


# ---------------------------------------------------------------------------
# Base64 image saving (OpenRouter path)
# ---------------------------------------------------------------------------

class TestSaveBase64Image:
    def test_saves_base64_to_file(self, tmp_path):
        from plugin.tools import _save_base64_image
        result = _save_base64_image(MOCK_BASE64_IMAGE, tmp_path)
        assert result is not None
        assert Path(result).exists()
        assert result.endswith(".png")

    def test_creates_output_directory(self, tmp_path):
        from plugin.tools import _save_base64_image
        output_dir = tmp_path / "nested" / "dir"
        result = _save_base64_image(MOCK_BASE64_IMAGE, output_dir)
        assert result is not None
        assert output_dir.exists()

    def test_returns_none_on_invalid_base64(self, tmp_path):
        from plugin.tools import _save_base64_image
        result = _save_base64_image("not-valid-base64", tmp_path)
        assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_image_create.py::TestUpscaleImage tests/test_image_create.py::TestSaveBase64Image -v
```

Expected: FAIL — `_upscale_image` and `_save_base64_image` don't exist yet.

- [ ] **Step 3: Commit tests only**

```bash
git add tests/test_image_create.py
git commit -m "test: add upscaling and base64 save tests"
```

---

### Task 7: Implement Upscaling and Base64 Saving

**Files:**
- Modify: `plugin/tools.py` — add `_upscale_image()` and `_save_base64_image()`

- [ ] **Step 1: Add upscaling and base64 save functions**

Append to `plugin/tools.py`:

```python
# ---------------------------------------------------------------------------
# Upscaling
# ---------------------------------------------------------------------------
def _upscale_image(
    image_url: str,
    max_width: int,
    max_height: int,
    output_dir: Path,
) -> Optional[str]:
    """Download image, upscale with Pillow LANCZOS, save locally.

    Returns local file path string on success, None if not needed or fails.
    """
    try:
        import requests
        from PIL import Image
    except ImportError:
        logger.debug("Pillow or requests not installed, skipping upscale")
        return None

    try:
        resp = requests.get(image_url, timeout=30)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content))

        scale = min(max_width / img.width, max_height / img.height)
        if scale <= 1.0:
            return None

        new_size = (int(img.width * scale), int(img.height * scale))
        img = img.resize(new_size, Image.Resampling.LANCZOS)

        output_dir.mkdir(parents=True, exist_ok=True)
        filename = f"image_{int(time.time())}.png"
        filepath = output_dir / filename
        img.save(filepath, format="PNG")
        return str(filepath)
    except Exception as e:
        logger.warning("Upscaling failed: %s", e)
        return None


def _save_base64_image(base64_url: str, output_dir: Path) -> Optional[str]:
    """Save a base64 data URL to a local file.

    Returns local file path string on success, None on failure.
    """
    try:
        from PIL import Image
    except ImportError:
        logger.debug("Pillow not installed, cannot save base64 image")
        return None

    try:
        # Extract base64 data from data URL
        if "," in base64_url:
            header, data = base64_url.split(",", 1)
        else:
            data = base64_url

        image_data = base64.b64decode(data)
        img = Image.open(io.BytesIO(image_data))

        output_dir.mkdir(parents=True, exist_ok=True)
        filename = f"image_{int(time.time())}.png"
        filepath = output_dir / filename
        img.save(filepath, format="PNG")
        return str(filepath)
    except Exception as e:
        logger.warning("Failed to save base64 image: %s", e)
        return None
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
python -m pytest tests/test_image_create.py::TestUpscaleImage tests/test_image_create.py::TestSaveBase64Image -v
```

Expected: All pass.

- [ ] **Step 3: Commit**

```bash
git add plugin/tools.py
git commit -m "feat: add upscaling and base64 image saving functions"
```

---

### Task 8: Write Tests for the Main image_create Tool Function

**Files:**
- Modify: `tests/test_image_create.py` — add main tool tests

- [ ] **Step 1: Add main tool function tests**

Append to `tests/test_image_create.py`:

```python
# ---------------------------------------------------------------------------
# Main tool function
# ---------------------------------------------------------------------------

class TestImageCreateTool:
    def test_empty_prompt_returns_error(self):
        from plugin.tools import image_create_tool
        result = json.loads(image_create_tool(prompt=""))
        assert "error" in result

    def test_none_prompt_returns_error(self):
        from plugin.tools import image_create_tool
        result = json.loads(image_create_tool(prompt=None))
        assert "error" in result

    def test_whitespace_only_prompt_returns_error(self):
        from plugin.tools import image_create_tool
        result = json.loads(image_create_tool(prompt="   "))
        assert "error" in result

    def test_invalid_aspect_ratio_defaults_to_square(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        mock_message = MagicMock()
        mock_message.images = [MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={"image_create": {}}):
                result = json.loads(image_create_tool(
                    prompt="test", aspect_ratio="invalid"
                ))

        call_args = mock_client.chat.completions.create.call_args
        assert call_args.kwargs["image_config"]["aspect_ratio"] == "1:1"
        assert result["success"] is True

    def test_custom_size_override(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("IMAGE_GEN_API_KEY", "sk-custom")
        mock_response = _make_mock_image_response()
        mock_client = MagicMock()
        mock_client.images.generate.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={
                "image_create": {"provider": "custom"}
            }):
                result = json.loads(image_create_tool(
                    prompt="test", size="256x256"
                ))

        call_args = mock_client.images.generate.call_args
        assert call_args.kwargs["size"] == "256x256"

    def test_hd_quality(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        mock_message = MagicMock()
        mock_message.images = [MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={"image_create": {}}):
                result = json.loads(image_create_tool(
                    prompt="test", quality="hd"
                ))

        call_args = mock_client.chat.completions.create.call_args
        assert call_args.kwargs["image_config"]["image_size"] == "2K"

    def test_missing_api_key_returns_error(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        monkeypatch.delenv("IMAGE_GEN_API_KEY", raising=False)

        result = json.loads(image_create_tool(prompt="test"))
        assert "error" in result
        assert "API key not set" in result["error"]

    def test_openrouter_provider_uses_chat_completions(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or")

        mock_message = MagicMock()
        mock_message.images = [MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={
                "image_create": {"provider": "openrouter"}
            }):
                result = json.loads(image_create_tool(prompt="test", aspect_ratio="landscape"))

        assert result["success"] is True
        assert result["provider"] == "openrouter"
        assert result["model"] == "flux.2-klein-4b"

        call_args = mock_client.chat.completions.create.call_args
        assert call_args.kwargs["modalities"] == ["image"]
        assert call_args.kwargs["image_config"]["aspect_ratio"] == "3:2"

    def test_custom_provider_uses_images_generate(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("IMAGE_GEN_API_KEY", "sk-custom")
        monkeypatch.setenv("IMAGE_GEN_BASE_URL", "http://localhost:8080/v1")
        mock_response = _make_mock_image_response()
        mock_client = MagicMock()
        mock_client.images.generate.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={
                "image_create": {"provider": "custom"}
            }):
                result = json.loads(image_create_tool(prompt="test"))

        assert result["success"] is True
        assert result["provider"] == "custom"

    def test_api_error_returns_json_error(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception("API error")

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={"image_create": {}}):
                result = json.loads(image_create_tool(prompt="test"))

        assert "error" in result
        assert "API error" in result["error"]

    def test_upscaled_flag_set_when_upscale_succeeds(self, monkeypatch, tmp_path):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("IMAGE_GEN_API_KEY", "sk-custom")
        mock_response = _make_mock_image_response()
        mock_client = MagicMock()
        mock_client.images.generate.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={
                "image_create": {"upscale": {"enabled": True, "max_width": 2048, "max_height": 2048}}
            }):
                with patch("plugin.tools._upscale_image", return_value=str(tmp_path / "upscaled.png")):
                    with patch("plugin.tools._get_hermes_home", return_value=tmp_path):
                        result = json.loads(image_create_tool(prompt="test"))

        assert result["success"] is True
        assert result.get("upscaled") is True

    def test_upscale_disabled_in_config(self, monkeypatch):
        from plugin.tools import image_create_tool
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
        mock_message = MagicMock()
        mock_message.images = [MagicMock(image_url=MagicMock(url=MOCK_BASE64_IMAGE))]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with patch("openai.OpenAI", return_value=mock_client):
            with patch("hermes_cli.config.load_config", return_value={
                "image_create": {"upscale": {"enabled": False}}
            }):
                with patch("plugin.tools._upscale_image") as mock_upscale:
                    result = json.loads(image_create_tool(prompt="test"))

        mock_upscale.assert_not_called()
        assert result["success"] is True
        assert "upscaled" not in result
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_image_create.py::TestImageCreateTool -v
```

Expected: FAIL — `image_create_tool` doesn't exist yet.

- [ ] **Step 3: Commit tests only**

```bash
git add tests/test_image_create.py
git commit -m "test: add main image_create tool function tests"
```

---

### Task 9: Implement the Main image_create Tool Function and Handler

**Files:**
- Modify: `plugin/tools.py` — add `image_create_tool()` and `image_create_handler()`

- [ ] **Step 1: Add helper for getting Hermes home**

Append to `plugin/tools.py`:

```python
def _get_hermes_home() -> Path:
    """Get the Hermes home directory, with fallback."""
    try:
        from hermes_constants import get_hermes_home
        return get_hermes_home()
    except (ImportError, Exception):
        return Path.home() / ".hermes"
```

- [ ] **Step 2: Add the main tool function and handler**

Append to `plugin/tools.py`:

```python
# ---------------------------------------------------------------------------
# Main tool function
# ---------------------------------------------------------------------------
def image_create_tool(
    prompt: str,
    aspect_ratio: str = "square",
    size: Optional[str] = None,
    quality: str = "standard",
) -> str:
    """Generate an image from a text prompt.

    Returns JSON string with success/error result.
    """
    try:
        if not prompt or not isinstance(prompt, str) or not prompt.strip():
            return json.dumps(
                {"error": "prompt is required and must be a non-empty string"},
                ensure_ascii=False,
            )

        aspect_ratio = (aspect_ratio or "square").lower().strip()
        if aspect_ratio not in VALID_ASPECT_RATIOS:
            logger.warning(
                "Invalid aspect_ratio '%s', defaulting to 'square'", aspect_ratio
            )
            aspect_ratio = "square"

        quality = (quality or "standard").lower().strip()
        if quality not in VALID_QUALITIES:
            logger.warning(
                "Invalid quality '%s', defaulting to 'standard'", quality
            )
            quality = "standard"

        image_size = size if size else ASPECT_RATIO_TO_SIZE[aspect_ratio]

        config = _load_config()
        provider_info = _resolve_provider(config)

        if not provider_info["api_key"]:
            env_var = API_KEY_ENV_MAP.get(provider_info["provider"], "API_KEY")
            return json.dumps(
                {"error": f"API key not set. Set the {env_var} environment variable."},
                ensure_ascii=False,
            )

        logger.info(
            "Generating image with %s (%s): %s",
            provider_info["provider"],
            provider_info["model"],
            prompt[:80],
        )

        # Use appropriate generation method based on provider
        if provider_info["is_openrouter"]:
            image_url = _generate_image_openrouter(
                prompt=prompt.strip(),
                model=provider_info["model"],
                api_key=provider_info["api_key"],
                base_url=provider_info["base_url"],
                aspect_ratio=aspect_ratio,
                quality=quality,
            )
        else:
            image_url = _generate_image(
                prompt=prompt.strip(),
                model=provider_info["model"],
                api_key=provider_info["api_key"],
                base_url=provider_info["base_url"],
                size=image_size,
                quality=quality,
            )

        # Handle OpenRouter base64 response — save to disk
        is_base64 = image_url.startswith("data:image/")
        output_dir = _get_hermes_home() / "images"

        if is_base64:
            local_path = _save_base64_image(image_url, output_dir)
            if not local_path:
                return json.dumps(
                    {"error": "Failed to save generated image"},
                    ensure_ascii=False,
                )
            result_url = local_path
        else:
            result_url = image_url

        # Attempt upscaling
        upscaled_path = None
        upscale_config = config.get("upscale", {})
        if upscale_config.get("enabled", True):
            max_width = upscale_config.get("max_width", 2048)
            max_height = upscale_config.get("max_height", 2048)
            upscaled_path = _upscale_image(
                result_url, max_width, max_height, output_dir
            )

        if upscaled_path:
            result_url = upscaled_path

        result = {
            "success": True,
            "image": result_url,
            "provider": provider_info["provider"],
            "model": provider_info["model"],
        }
        if upscaled_path:
            result["upscaled"] = True

        return json.dumps(result, ensure_ascii=False)

    except ImportError as e:
        logger.error("Missing dependency: %s", e)
        return json.dumps(
            {"error": f"Missing dependency: {e}"},
            ensure_ascii=False,
        )
    except Exception as e:
        logger.error("Error generating image: %s", e, exc_info=True)
        return json.dumps(
            {"error": f"Error generating image: {e}"},
            ensure_ascii=False,
        )


# ---------------------------------------------------------------------------
# Plugin handler
# ---------------------------------------------------------------------------
def image_create_handler(args: dict, **kwargs) -> str:
    """Handler for the image_create tool.

    Follows the plugin contract: accepts args dict, returns JSON string.
    """
    try:
        prompt = args.get("prompt", "")
        if not prompt:
            return json.dumps(
                {"error": "prompt is required for image generation"}
            )
        return image_create_tool(
            prompt=prompt,
            aspect_ratio=args.get("aspect_ratio", "square"),
            size=args.get("size"),
            quality=args.get("quality", "standard"),
        )
    except Exception as e:
        return json.dumps({"error": str(e)})
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
python -m pytest tests/test_image_create.py::TestImageCreateTool -v
```

Expected: All pass.

- [ ] **Step 3: Run ALL tests**

```bash
python -m pytest tests/ -v
```

Expected: All tests pass.

- [ ] **Step 4: Commit**

```bash
git add plugin/tools.py
git commit -m "feat: add image_create tool function and plugin handler"
```

---

### Task 10: Update Plugin Registration and Manifest

**Files:**
- Modify: `plugin/__init__.py` — replace with image_create registration
- Modify: `plugin/plugin.yaml` — update manifest

- [ ] **Step 1: Update plugin/__init__.py**

Replace all contents:

```python
"""image_create Hermes plugin — register entry point.

This module is the entry point for the Hermes plugin system.
The `register(ctx)` function is called by the PluginManager
when the plugin is discovered and loaded.
"""

import logging
import shutil
from pathlib import Path

from . import schemas, tools

logger = logging.getLogger(__name__)


def _install_skill():
    """Copy our skill to ~/.hermes/skills/ on first load."""
    try:
        from hermes_cli.config import get_hermes_home
        dest = get_hermes_home() / "skills" / "image_create" / "SKILL.md"
    except Exception:
        dest = Path.home() / ".hermes" / "skills" / "image_create" / "SKILL.md"
    if dest.exists():
        return
    source = Path(__file__).parent.parent / "skill" / "SKILL.md"
    if source.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)


def register(ctx):
    """Register all tools and hooks with the plugin context."""
    ctx.register_tool(
        name=schemas.IMAGE_CREATE_SCHEMA["name"],
        toolset="image_create",
        schema=schemas.IMAGE_CREATE_SCHEMA,
        handler=tools.image_create_handler,
    )

    _install_skill()
```

- [ ] **Step 2: Update plugin/plugin.yaml**

Replace all contents:

```yaml
name: image_create
version: 0.1.0
description: Generate images using OpenRouter or custom OpenAI-compatible endpoints
author: Your Name
provides_tools:
  - image_create
```

- [ ] **Step 3: Update test_plugin.py for new manifest**

Update `TestPluginYaml.test_tool_names_match_schema`:

```python
def test_tool_names_match_schema(self):
    """Every tool in plugin.yaml should have a matching schema."""
    manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text())
    from plugin.schemas import IMAGE_CREATE_SCHEMA

    for tool_name in manifest["provides_tools"]:
        assert IMAGE_CREATE_SCHEMA["name"] == tool_name
```

Update `TestToolHandlers` to test `image_create_handler`:

Replace all `example_tool_handler` references with `image_create_handler`:

```python
class TestToolHandlers:
    def test_handler_returns_json_string(self):
        from plugin.tools import image_create_handler
        result = image_create_handler({"prompt": "a cat"})
        assert isinstance(result, str)
        data = json.loads(result)
        assert isinstance(data, dict)

    def test_handler_empty_prompt_returns_error(self):
        from plugin.tools import image_create_handler
        result = image_create_handler({"prompt": ""})
        data = json.loads(result)
        assert "error" in data

    def test_handler_does_not_raise(self):
        from plugin.tools import image_create_handler
        try:
            result = image_create_handler(None)
            data = json.loads(result)
            assert "status" in data or "error" in data
        except Exception:
            pytest.fail("Handler raised an exception instead of returning error JSON")
```

- [ ] **Step 4: Run all tests**

```bash
python -m pytest tests/ -v
```

Expected: All pass.

- [ ] **Step 5: Commit**

```bash
git add plugin/__init__.py plugin/plugin.yaml tests/test_plugin.py
git commit -m "feat: update plugin registration and manifest for image_create"
```

---

### Task 11: Update pyproject.toml Dependencies

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 1: Update project metadata and dependencies**

Replace all contents:

```toml
[build-system]
requires = ["setuptools>=68.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "hermes-plugin-image-create"
version = "0.1.0"
description = "Hermes plugin for image generation via OpenRouter and custom endpoints"
readme = "README.md"
license = {text = "MIT"}
requires-python = ">=3.11"
authors = [
    {name = "Your Name", email = "your.email@example.com"},
]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Programming Language :: Python :: 3.13",
]
dependencies = [
    "openai>=1.0.0",
    "Pillow>=10.0.0",
    "requests>=2.28.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pyyaml>=6.0",
    "hermes-agent @ git+https://github.com/NousResearch/hermes-agent.git",
]

[project.entry-points."hermes_agent.plugins"]
image_create = "plugin"

[tool.setuptools.packages.find]
include = ["plugin*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
```

- [ ] **Step 2: Run all tests**

```bash
python -m pytest tests/ -v
```

Expected: All pass.

- [ ] **Step 3: Commit**

```bash
git add pyproject.toml
git commit -m "chore: update dependencies and project metadata for image_create"
```

---

### Task 12: Update the Skill

**Files:**
- Modify: `skill/SKILL.md`

- [ ] **Step 1: Replace skill/SKILL.md**

Replace all contents:

```markdown
---
name: image-create
description: Generate images from text prompts using OpenRouter or custom endpoints
author: Your Name
version: 0.1.0
tags:
  - image
  - generation
  - openrouter
requires_tools:
  - image_create
provides_commands: []
---

# Image Create Skill

## When to Use

Use this skill when the user asks you to generate, create, or produce an image from a text description. Call the `image_create` tool directly — do not attempt to generate images using code execution or other methods.

## Procedure

1. **Call `image_create`** with the user's prompt. Be descriptive — include style, mood, lighting, composition details. If the user's prompt is brief, enhance it with reasonable details.

2. **Choose an aspect ratio** based on the use case:
   - `square` (1:1) — default, good for social media
   - `landscape` (3:2) — photos, presentations
   - `portrait` (2:3) — character art, mobile wallpapers
   - `panoramic` (16:9) — wallpapers, banners
   - `cinematic` (9:16) — phone wallpapers, stories
   - `ultrawide` (21:9) — ultra-wide banners

3. **Set quality** to `hd` when the user requests high detail or large prints; otherwise use `standard`.

4. **Display the result** using markdown image syntax: `![description](URL)`

## Pitfalls

- **Do not use execute_code** for image generation — call `image_create` directly.
- **Base64 responses** from OpenRouter are saved locally — display them as file paths or copy to a shareable location.
- **API errors** may occur due to rate limits or invalid prompts — retry once with a modified prompt if appropriate.
- **Aspect ratio names** are user-friendly names (square, landscape, etc.), not raw ratios like "16:9".

## Verification

After calling `image_create`:
1. Check the response for `"success": true`
2. Extract the `image` field (URL or local path)
3. Display it with markdown: `![description](image_url)`
4. If the response contains an error, explain it to the user and suggest alternatives
```

- [ ] **Step 2: Run skill tests**

```bash
python -m pytest tests/test_skill.py -v
```

Expected: Tests may fail if frontmatter doesn't match — verify and adjust if needed.

- [ ] **Step 3: Commit**

```bash
git add skill/SKILL.md
git commit -m "docs: update skill for image_create context"
```

---

### Task 13: Final Verification and Cleanup

**Files:**
- All test files
- `tests/test_skill.py` — verify compatibility

- [ ] **Step 1: Run full test suite**

```bash
python -m pytest tests/ -v --tb=short
```

Expected: All tests pass.

- [ ] **Step 2: Verify no example code remains**

```bash
grep -r "example_tool" plugin/ tests/
```

Expected: No matches.

- [ ] **Step 3: Final commit**

```bash
git add -A
git commit -m "chore: final cleanup and verification"
```

---

## Self-Review

**Spec coverage check:**
- ✅ Config section `image_create` (not `image_gen`) — Task 2/3
- ✅ Default provider `openrouter` — Task 3
- ✅ Default model `flux.2-klein-4b` — Task 3
- ✅ `modalities=["image"]` for OpenRouter — Task 4/5
- ✅ 10 aspect ratios — Task 1 (schema), Task 3 (constants)
- ✅ Base64 response handling — Task 6/7
- ✅ Upscaling for both paths — Task 6/7
- ✅ Custom provider support — Task 3/5/8/9
- ✅ Skill update — Task 12
- ✅ Dependencies bundled — Task 11
- ✅ No core changes needed — all code is self-contained in plugin

**Placeholder scan:** None found. All steps contain complete code.

**Type consistency:** All function signatures match between tests and implementations. `image_create_handler` accepts `args: dict, **kwargs` and returns `str`. `image_create_tool` accepts `prompt`, `aspect_ratio`, `size`, `quality` and returns `str`.
