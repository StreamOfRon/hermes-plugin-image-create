# Design: image_create Plugin Migration

**Date:** 2026-04-05
**Status:** Draft — awaiting review

## Overview

Migrate the `image_create` tool from hermes-agent core (`tools/image_tool.py`) into a standalone Hermes plugin (`hermes-plugin-image-create`). The plugin provides identical functionality with zero core code changes.

## Problem

The core's `image_gen` config section does not allow specifying a different endpoint URL. Users need endpoint control for custom providers. A plugin with its own config section solves this.

## Architecture

### Plugin Structure

```
hermes-plugin-image-create/
├── plugin/
│   ├── plugin.yaml          # Manifest: name=image_create, version, provides_tools
│   ├── __init__.py          # register(ctx) — registers tool + bundles skill
│   ├── schemas.py           # IMAGE_CREATE_SCHEMA (OpenAI format)
│   └── tools.py             # image_create_tool handler + all helpers
├── skill/
│   └── SKILL.md             # AI instructions for when/how to use image_create
├── tests/
│   ├── test_plugin.py       # Plugin loading, schema, handler contract tests
│   └── test_skill.py        # Skill frontmatter + structure tests
└── pyproject.toml           # Package config with dependencies
```

### Config

The plugin reads its own `image_create` section from `~/.hermes/config.yaml`:

```yaml
image_create:
  provider: openrouter        # openrouter | custom
  model: flux.2-klein-4b    # empty = provider default (prefixed with black-forest-labs/ for OpenRouter)
  base_url: ""                # for custom endpoints
  upscale:
    enabled: true
    max_width: 2048
    max_height: 2048
```

Config loading uses `hermes_cli.config.load_config()` from the core (available at runtime), falling back to defaults if unavailable.

### Dependencies

- **openai** — SDK for API calls (bundled in pyproject.toml)
- **Pillow** — Local image upscaling (bundled)
- **requests** — Image download for upscaling (bundled)

### Tool Schema

```python
{
    "name": "image_create",
    "description": "Generate images from text prompts using OpenRouter or custom OpenAI-compatible endpoints. Returns a URL to the generated image. Display it using markdown: ![description](URL)",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "Detailed text description of the image to generate. Be specific and descriptive."
            },
            "aspect_ratio": {
                "type": "string",
                "enum": ["square", "portrait", "landscape", "tall", "wide", "standard", "classic", "cinematic", "panoramic"],
                "description": "Aspect ratio of the generated image.",
                "default": "square"
            },
            "size": {
                "type": "string",
                "description": "Override the image size (e.g. '1024x1024'). If not provided, size is derived from aspect_ratio."
            },
            "quality": {
                "type": "string",
                "enum": ["standard", "hd"],
                "description": "Image quality. 'standard' is faster, 'hd' is higher detail.",
                "default": "standard"
            }
        },
        "required": ["prompt"]
    }
}
```

### Provider Resolution

| Provider | Default Model | Base URL | API Key Env Var |
|----------|--------------|----------|-----------------|
| `openrouter` | `black-forest-labs/flux.2-klein-4b` | `https://openrouter.ai/api/v1` | `OPENROUTER_API_KEY` |
| `custom` | `dall-e-3` | `IMAGE_GEN_BASE_URL` env or config | `IMAGE_GEN_API_KEY` |

### Image Generation Paths

- **OpenRouter**: `client.chat.completions.create()` with `modalities=["image"]` and `image_config` containing `aspect_ratio` and `image_size`. Response contains base64 data URLs in `message.images[0].image_url.url`.
- **Custom/OpenAI-compatible**: `client.images.generate()` — standard OpenAI `/images/generation` endpoint. Response contains remote URLs in `response.data[0].url`.

### OpenRouter Special Handling

The OpenRouter path differs from the core's implementation in several ways:

1. **Modalities**: Uses `["image"]` not `["image", "text"]` — FLUX is image-only
2. **Aspect ratios**: Supports 10 OpenRouter-native ratios:
   - `square` → `1:1` (1024×1024)
   - `portrait` → `2:3` (832×1248)
   - `landscape` → `3:2` (1248×832)
   - `tall` → `3:4` (864×1184)
   - `standard` → `4:3` (1184×864)
   - `classic` → `4:5` (896×1152)
   - `wide` → `5:4` (1152×896)
   - `cinematic` → `9:16` (768×1344)
   - `panoramic` → `16:9` (1344×768)
   - `ultrawide` → `21:9` (1536×672)
3. **Quality → image_size mapping**: `standard` → `1K`, `hd` → `2K`
4. **Response format**: Base64 data URLs (`data:image/png;base64,...`) — the handler saves these to disk and returns a local file path, not a remote URL
5. **Upscaling**: Skipped for OpenRouter responses since the image is already local (base64 → disk). Upscaling config still applies if user wants larger output.

### Upscaling

- **OpenRouter**: Image is already local (saved from base64). Upscaling applies directly to the saved file.
- **Custom**: Downloads generated image via `requests`, then upscales with Pillow `LANCZOS`.
- Saves to `~/.hermes/images/` with timestamp filename
- Skips if image already at or above target dimensions
- Graceful fallback: if upscaling fails, returns original

### Availability Check

The plugin does NOT use `check_fn` like the core registry. Instead, the handler validates at runtime:
- Checks for API key presence
- Returns descriptive error JSON if missing
- Dependencies (`openai`, `Pillow`, `requests`) are installed via pip

### Skill

The bundled skill instructs the AI on:
- When to use `image_create` vs other image tools
- How to write effective prompts
- Aspect ratio guidance (10 ratios available)
- How to display results (markdown image syntax)

## Key Differences from Core

| Aspect | Core (`image_tool.py`) | Plugin |
|--------|----------------------|--------|
| Config section | `image_gen` | `image_create` |
| Default provider | `openai` | `openrouter` |
| Default model | `dall-e-3` | `black-forest-labs/flux.2-klein-4b` |
| Registration | `registry.register()` | `ctx.register_tool()` |
| Availability | `check_fn` in registry | Runtime validation in handler |
| Dependencies | Assumed installed | Bundled in pyproject.toml |
| Hermes home | `hermes_constants.get_hermes_home()` | Same, with fallback to `Path.home() / ".hermes"` |
| Endpoint control | Limited (via `image_gen.base_url`) | Full control via `image_create.base_url` |
| OpenRouter modalities | `["image", "text"]` | `["image"]` |
| Aspect ratios | 3 (square/landscape/portrait) | 10 (OpenRouter-native) |
| Response handling | Remote URLs | Base64 → local file |

## Error Handling

All handlers catch exceptions and return JSON-encoded error strings. No exceptions propagate.

## Testing

- Unit tests for config loading, provider resolution, schema validation
- Handler contract tests (JSON returns, no raises, success/error paths)
- Mocked API calls for generation paths
- Upscaling tests with mock images
- Base64 decoding and file saving tests for OpenRouter path

## Migration Steps

1. Update `plugin/schemas.py` with `IMAGE_CREATE_SCHEMA`
2. Port all functions from `tools/image_tool.py` into `plugin/tools.py`
3. Update config key from `image_gen` to `image_create`
4. Change defaults to openrouter + flux.2-klein-4b
5. Update OpenRouter path to use `modalities=["image"]` and handle base64 responses
6. Expand aspect ratio support to 10 OpenRouter-native ratios
7. Update `plugin/__init__.py` to register `image_create` tool
8. Update `plugin/plugin.yaml` manifest
9. Update `pyproject.toml` with dependencies and entry point
10. Update skill/SKILL.md for image_create context
11. Update tests for the new tool
12. Verify no core changes needed
