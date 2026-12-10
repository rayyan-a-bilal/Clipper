"""
Adapter implementations for clipper (GPU/ffmpeg/network/model access).
"""

from .credentials import (
    CredentialError,
    Credentials,
    load_youtube,
)
from .llm import LLMClient, LLMError, MockLLM, OllamaLLMClient, get_llm_client
from .media import FFmpegMediaAdapter, FixtureMediaAdapter, MediaAdapter, get_adapter
from .post import (
    InstagramAdapter,
    ManualPackageAdapter,
    NotPostedError,
    PostAdapter,
    TikTokAdapter,
    YouTubeShortsAdapter,
    get_post_adapter,
)
from .render import (
    FFmpegRenderAdapter,
    FixtureRenderAdapter,
    RenderAdapter,
    get_render_adapter,
    reset_render_adapter,
)
from .vision import (
    FFmpegVisionAdapter,
    FixtureVisionAdapter,
    VisionAdapter,
    get_vision_adapter,
)

__all__ = [
    "MediaAdapter",
    "FFmpegMediaAdapter",
    "FixtureMediaAdapter",
    "get_adapter",
    "LLMClient",
    "LLMError",
    "MockLLM",
    "OllamaLLMClient",
    "get_llm_client",
    "VisionAdapter",
    "FFmpegVisionAdapter",
    "FixtureVisionAdapter",
    "get_vision_adapter",
    "RenderAdapter",
    "FFmpegRenderAdapter",
    "FixtureRenderAdapter",
    "get_render_adapter",
    "reset_render_adapter",
    # M10b — posting adapters + credential channel (docs/spec/m10.md)
    "PostAdapter",
    "YouTubeShortsAdapter",
    "ManualPackageAdapter",
    "TikTokAdapter",
    "InstagramAdapter",
    "NotPostedError",
    "get_post_adapter",
    "Credentials",
    "CredentialError",
    "load_youtube",
    "FixtureGpuAdapter",
    "GpuError",
    "NvidiaSmiGpuAdapter",
]
from .gpu import (
    FixtureGpuAdapter,
    GpuError,
    NvidiaSmiGpuAdapter,
)
