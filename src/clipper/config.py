"""
Configuration management for clipper.
"""

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class StorageError(RuntimeError):
    """The configured storage root is unusable (unmounted drive, not
    writable). Typed failure with a concrete message — never a silent
    swallow (2026-12-08 HDD migration gate)."""


def _mount_points(mount_lines) -> set[str]:
    """Pure: `/proc/mounts`-format text → set of mountpoint paths."""
    points = set()
    for line in mount_lines:
        parts = line.split()
        if len(parts) >= 2:
            points.add(parts[1])
    return points


def storage_root_problem(root, mount_lines=None) -> str | None:
    """Pure mount-health check for the clipper storage root.

    Failure mode this exists for (2026-12-08 HDD migration): the rai-storage
    HDD is unmounted while `/mnt/rai-storage` remains as an empty directory
    on the root SSD — writes silently fill the SSD instead of failing. If
    the root lives under `/mnt/<x>`, require `/mnt/<x>` to be a real
    mountpoint. Non-`/mnt` roots (./data, /tmp, home) are never gated.

    Returns concrete problem text, or None when the root passes. Writability
    is probed at the I/O edge (`load_config`), not here.
    """
    root = Path(root)
    parts = root.parts  # ('/', 'mnt', 'rai-storage', 'clips')
    if len(parts) >= 3 and parts[1] == "mnt":
        mountpoint = "/" + "/".join(parts[1:3])  # /mnt/rai-storage
        if mount_lines is None:
            mount_lines = Path("/proc/mounts").read_text().splitlines()
        if mountpoint not in _mount_points(mount_lines):
            return (
                f"storage root {root} is under {mountpoint}, which is NOT a "
                f"mounted filesystem — the rai-storage HDD may be unmounted; "
                f"refusing to write clips to the root disk"
            )
    return None


class PathsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    data_dir: str = Field(default="./data")

class DevicesConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    ffmpeg: str | None = None
    ffprobe: str | None = None
    nvidia_smi: str | None = None
    # M6a — vision-segment GPU (docs/spec/m6.md): GPU0 2080 Super only; the
    # P100s never do video. Backward compatible: new key, existing configs
    # (and env without CLIPPER_DEVICES_VISION) load unchanged.
    vision: str = "cuda:0"

class LLMConfig(BaseSettings):
    """LLM settings (M5a — managed Ollama runtime).

    New keys (M5a, see docs/spec/llm.md / docs/spec/m5.md):
    provider, manage_runtime, base_url, runtime_port, gpu_index, model,
    models_dir, num_ctx, num_batch, temperature, num_predict, timeout_s,
    startup_timeout_s, max_retries, batch_size, max_batch_tokens,
    context_before_s, context_after_s.

    Backward compatible: pre-M5a configs (endpoint/api_key/timeout) still
    load unchanged — the old keys are accepted and `endpoint` is mirrored
    into `base_url` when no explicit base_url was provided.
    """

    model_config = SettingsConfigDict(env_prefix="CLIPPER_", extra="ignore")

    # -- M5a managed Ollama runtime (defaults) --
    provider: str = "ollama"
    manage_runtime: bool = True
    base_url: str = "http://127.0.0.1:11435"
    runtime_port: int = 11435
    gpu_index: int = 1
    model: str = "gemma4:12b"
    models_dir: str | None = None
    num_ctx: int = 16384  # PER REQUEST, not cumulative (docs/spec/llm.md)
    num_batch: int = 256
    temperature: float = 0.1
    num_predict: int = 2048  # raised 1024->2048 (thinking model, docs/spec/llm.md)
    timeout_s: int = 300
    startup_timeout_s: int = 60
    max_retries: int = 2
    batch_size: int = 5
    max_batch_tokens: int = 6000
    context_before_s: float = 10.0
    context_after_s: float = 10.0

    # -- legacy pre-M5a keys (kept for backward-compatible configs) --
    endpoint: str = "http://127.0.0.1:8081/v1"
    api_key: str | None = None
    timeout: int = 300

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_llm_keys(cls, data):  # ty: ignore[invalid-argument-type]
        """Accept pre-M5a configs (`endpoint`/`api_key`/`timeout`)."""
        if not isinstance(data, dict):
            return data
        legacy_endpoint = data.get("endpoint")
        if legacy_endpoint is not None and data.get("base_url") is None:
            new = dict(data)
            new["base_url"] = str(legacy_endpoint)
            new.setdefault("provider", "ollama")
            new.setdefault("manage_runtime", True)
            return new
        return data

class ASRConfig(BaseSettings):
    """M2 ASR knobs (2026-12-07: `device=auto` is the default — use GPU0
    when the GPU is actually usable, fall back to CPU with diagnostics.
    Explicit `cpu` / `cuda[:N]` still work for pinning.)"""

    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    model: str = "large-v3-turbo"
    # Device policy (2026-12-07, user request: "use the GPU when
    # transcribing"):
    #   "auto"  — try GPU0 (cuda:0, float16 → int8) first, then CPU. This
    #             is the default: a busy/VRAM-starved GPU degrades to CPU
    #             instead of failing the job (button-robustness doctrine).
    #   "cpu"   — always CPU.
    #   "cuda" / "cuda:N" — always that GPU (index N), never fall back.
    device: str = "auto"
    compute_type: str = "int8"  # "float16" on cuda, "int8" / "float32" on cpu
    word_timestamps: bool = True
    # M3d (2026-12-07, spec m3.md): both knobs were previously hardcoded in
    # the adapter (vad_filter=True / beam_size=5) — the config values now
    # WIRE them (defaults preserve the old behavior exactly).
    vad_filter: bool = True
    # Greedy (1) is ~1.5-2x faster on large-v3-turbo and quality-neutral for
    # short-form; 5 preserves the historical default.
    beam_size: int = 5
    condition_on_previous_text: bool = False

class ClipGateConfig(BaseModel):
    """M5c quality-gate thresholds (defaults fixed by docs/spec/m5.md:
    weighted >= 7.2 AND hook >= 6 AND self_contained >= 7)."""

    weighted: float = 7.2
    hook: int = 6
    self_contained: int = 7


class ClipsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    target_count: int = 3
    max_count: int = 5
    # SPLIT POLICY, not a validity fence (CF-1, 2026-12-18 — D-M5-CF1-1):
    # a clip may be ANY length. These knobs are the DOCUMENTED CONTRACT
    # MIRROR only (cuts.py MIN_CLIP_S/MAX_CLIP_S are the policy constants;
    # nothing — not even cuts.py — reads these fields).
    min_duration: float = 30.0
    max_duration: float = 180.0
    overlap_threshold: float = 0.3
    # M7i-1 (docs/spec/m7.md, 2026-12-12): the hook overlay is no longer
    # auto-burned — this knob is RETIRED FROM CONSUMPTION (kept for a
    # future studio S5 opt-in; `hook_overlay` stays as metadata data).
    hook_overlay_duration: float = 2.5
    # M4a — niche -> keywords; empty by default (niche score falls back to
    # neutral 0.5). Backward compatible: existing configs load unchanged.
    niche_keywords: dict[str, list[str]] = {}
    # M5c — quality-gate thresholds (defaults fixed by docs/spec/m5.md).
    gate: ClipGateConfig = Field(default_factory=ClipGateConfig)

class FacesConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    detection_fps: float = 3.0
    min_detection_confidence: float = 0.5
    iou_threshold: float = 0.5
    # M6a — per-clip vision segment parameters (docs/spec/m6.md):
    # fps = min(native, vision_fps_cap); native 0/unknown -> vision_fps_cap;
    # 960x540 fit, aspect preserved, no padding, even dims.
    vision_fps_cap: float = 30.0
    vision_width: int = 960
    vision_height: int = 540
    # M6b — YuNet ONNX face detector (docs/spec/m6.md): the detector runs
    # the YuNet model at a fixed square input (det_size x det_size) on
    # GPU0 via onnxruntime CUDAExecutionProvider.
    model_path: str = "data/models/yunet.onnx"
    score_threshold: float = 0.6
    nms_threshold: float = 0.3
    top_k: int = 5000
    det_size: int = 640
    # M6f — face_follow (face-stabilized zoom crop; docs/spec/m6.md):
    # enabled = the `face_follow` layout is auto-selectable (dashboard /
    # CLI can still force any layout via `--layout`); follow_persistence_min
    # = the dominant track's persistence bar BELOW which face_track does
    # not apply but face_follow does (default 0.3).
    face_follow_enabled: bool = True
    follow_persistence_min: float = 0.3
    # P2 (pipeline-speed-2026-12-10): clips are laid out CONCURRENTLY by
    # this many worker threads (one shared ORT session — Run() is
    # thread-safe; numpy/cv2 release the GIL). 1 = strictly serial.
    layout_workers: int = 2

class SubjectsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    # UR-2 (subject-track card 2026-12-14): universal subject detection
    # — YOLO-class ONNX through the already-installed onnxruntime
    # (D-UR-1: no new Python packages). CPU is the DEFAULT; `device`
    # "cuda:<i>" is the explicit GPU0 opt-in behind the cuda_env
    # discipline (fails loudly, never silently). Model install: `bash
    # scripts/install_models.sh` (checksum pinned; never auto-downloaded).
    model_path: str = "data/models/yolo11n.onnx"
    device: str = "cpu"
    # Candidate-rich default (D-UR-7 — the picker UI browses candidates;
    # consumers may re-filter). iou_threshold = the NMS suppression bar.
    score_threshold: float = 0.3
    iou_threshold: float = 0.5
    det_size: int = 640

class CaptionsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    font: str = "Montserrat ExtraBold"
    font_size: int = 88
    margin_v: int = 450
    safe_zone_right: int = 150
    safe_zone_top: int = 220
    max_words_per_group: int = 4
    max_chars_per_line: int = 20
    max_lines: int = 2
    karaoke_highlight: str = "yellow"

class RenderConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    output_width: int = 1080
    output_height: int = 1920
    crf: int = 14
    encoder: str = "h264_nvenc"
    # M7a — NVENC quality/preset + hwaccel (docs/spec/m7.md decisions 1-5;
    # backward compatible: all additive, existing keys untouched).
    mezz_cq: int = 16
    final_cq: int = 19
    nvenc_preset: str = "p5"
    hwaccel: str = "cuda"
    cpu_render: bool = False
    # P3 (pipeline-speed-2026-12-10): clips render CONCURRENTLY by this
    # many worker threads (each clip writes its own dir; ffmpeg is a
    # subprocess per call). NVENC sessions share the encoder — 2 is the
    # measured sweet spot on the 2080S; 1 = strictly serial.
    # P6 (post-deploy 2026-12-10): 0 = AUTO — probe GPU0 free VRAM at
    # stage start and scale min(VRAM/450MiB, cores/2, 4); unknown
    # telemetry falls back to 2 (the P3 measured value). DEFAULT is 0
    # (auto) as of P5b (2026-12-10, user directive: the box must work
    # well with NO env management — the measured-safe behaviour is the
    # baked-in default).
    render_workers: int = 0
    # P5a (post-deploy 2026-12-10): comma-separated GPU indices the render
    # pool spreads clips across ("0,1,2"). NVENC/NVDEC proven working on
    # all three GPUs incl. the P100s; layout/ASR stay GPU0 (ORT/ct2
    # reject cc 6.0). Default "0,1,2" as of P5b (2026-12-10): the render
    # pool uses every GPU the box has out of the box; set "0" (env or
    # .env) to pin everything to GPU0 exactly as before P5a.
    gpu_indices: str = "0,1,2"


class WorkerConfig(BaseSettings):
    """P5b (multigpu-2026-12-10 §3) — multi-job orchestration knobs.

    max_concurrent_jobs: how many DIFFERENT jobs the worker/dashboard may
    run at once. 1 = the M8b/M12 contract (one global worker.lock, one
    job at a time). >1 swaps the global lock for a PER-JOB lock (a job
    that is already running still refuses a second run) and a shared
    GPU0-compute flock serializes the ASR/layout sections while the rest
    of the pipelines overlap. Default 2: on this box (6 cores) two
    pipelines overlap render (NVENC) with compute (ASR/layout) for the
    projected ~1.5-2x throughput (multigpu card §3).
    """

    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    max_concurrent_jobs: int = Field(default=2, ge=1)

class PostingConfig(BaseSettings):
    """M10a — posting surface (docs/spec/m10.md m10-4; M10-0 record m10-10).

    v1 target = LOCAL STAGING ONLY (m10-4) by default — platform adapters
    are their own later cards (m10-4), and M10b is exactly such a carded
    surface: `timeout_s` + `credentials_file` are additive keys read
    ONLY by an explicitly constructed live adapter (never by the v1
    staging path). The v1 path (default `adapter="staging"`) stays
    zero-network / zero-credential. Backward compatible: existing configs
    (and env without CLIPPER_POSTING_*) load unchanged; both M10b keys
    have safe defaults (the credentials path is a canonical location,
    not a required file — a missing file is a clean `CredentialError`)."""

    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    adapter: str = "staging"  # m10-4: "staging" is the only v1 adapter
    outbox_dir: str = "data/outbox"  # m10-4 staging destination default
    # M10b (platform-adapter card): additive live-adapter surface. The
    # adapter is still "staging" by default; these keys are read ONLY by
    # an explicitly constructed live adapter (youtube_shorts) or a carded
    # live path — the v1 default flow never touches them.
    timeout_s: float = 30.0  # httpx.Client timeout for live platform calls
    # M10c (m10-11, 2026-12-03): worker retry knobs — feed
    # `posting.backoff_delay(attempts, retry_base_s)` on retryable
    # failures; `attempts >= max_attempts` -> `failed` (terminal until
    # explicit `post-retry`). Additive, backward compatible.
    max_attempts: int = Field(default=3, ge=1)
    retry_base_s: float = Field(default=60.0, ge=0.0)
    # 0600 JSON credential fallback (the env triple ALWAYS takes
    # precedence); the default path keeps missing-credential errors
    # concrete (m10-4 rule; a non-0600 file is refused at load time).
    credentials_file: str | None = "data/credentials/youtube.json"
    # M10x (T1/I1): additive platform secret files — the same 0600-file
    # discipline, one file per platform (docs/spec/cards/social-
    # posting-2026-12-10.md). None disables the platform with a concrete
    # CredentialError at adapter construction — never a silent v1 path.
    tiktok_credentials_file: str | None = "data/credentials/tiktok.json"
    instagram_credentials_file: str | None = "data/credentials/instagram.json"
    r2_credentials_file: str | None = "data/credentials/r2.json"


class SourcesConfig(BaseSettings):
    """M11 — URL sources (docs/spec/m11.md m11-2/m11-3/m11-9).

    Download lane knobs: where downloaded source files land and the max
    video height requested from the downloader. Backward compatible:
    new section, existing configs (and env without `CLIPPER_SOURCES_*`)
    load unchanged.
    """

    model_config = SettingsConfigDict(env_prefix="CLIPPER_")

    dir: str = "data/sources"  # CWD-relative download destination (m11-2)
    max_height: int = 1080  # height cap in the yt-dlp format pick (m11-3)
    # 2026-12-07 (yt-dlp EJS fix) — yt-dlp's YouTube extractor needs a JS
    # runtime; only `deno` is enabled by default and this host has node
    # (v22) but no deno, so the download lane enables node explicitly.
    # Runtime NAMES (yt-dlp `js_runtimes`); an empty list disables JS
    # extraction entirely (yt-dlp then warns and formats may be missing).
    js_runtimes: list[str] = ["node"]
    # 2026-12-07 (same fix) — newer YouTube videos also need yt-dlp's
    # challenge-solver script distribution; `ejs:github` is yt-dlp's
    # recommended source (the solver is fetched once and cached locally;
    # set to [] to disable remote component fetching).
    remote_components: list[str] = ["ejs:github"]
    # S3U (studio-redesign card, user decision D3, 2026-12-11) — local
    # file upload intake: size cap in MiB and the extension allowlist
    # (the stored name is ALWAYS server-derived; the client content-type
    # is untrusted and ignored — the ingest probe is the truth).
    upload_max_mb: int = 4096
    upload_extensions: list[str] = ["mp4", "mov", "mkv", "webm", "m4v", "avi"]


class WebConfig(BaseSettings):
    """M13 — public-exposure security knobs (docs/spec/m13.md DECIDED 2026-12-08).

    `auth` is the master switch: FALSE (default) keeps today's loopback /
    SSH-tunnel behaviour byte-identical (test-pinned — the whole existing
    suite and the tunnel path never regress). TRUE turns on accounts +
    sessions + CSRF + audit log + shutdown rate limit (m13-3 amended,
    m13-4, m13-5). Env alternative: `CLIPPER_WEB_AUTH=1`.
    """

    model_config = SettingsConfigDict(env_prefix="CLIPPER_WEB_")

    auth: bool = False
    # Session lifetime in days (fixed TTL; no sliding — boring).
    session_ttl_days: int = 14
    # Hosts the dashboard may be reached under (Origin/Host check, m13-4).
    # Empty = derive from the request's Host header (same-origin only).
    allowed_hosts: list[str] = []


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    paths: PathsConfig = PathsConfig()
    devices: DevicesConfig = DevicesConfig()
    llm: LLMConfig = LLMConfig()
    asr: ASRConfig = ASRConfig()
    clips: ClipsConfig = ClipsConfig()
    faces: FacesConfig = FacesConfig()
    captions: CaptionsConfig = CaptionsConfig()
    render: RenderConfig = RenderConfig()
    posting: PostingConfig = PostingConfig()  # M10a (m10-4) — new section
    sources: SourcesConfig = SourcesConfig()  # M11 (m11-9) — new section
    web: WebConfig = WebConfig()  # M13 (m13-3 amended) — new section
    worker: WorkerConfig = WorkerConfig()  # P5b (multigpu) — new section
    subjects: SubjectsConfig = SubjectsConfig()  # UR-2 (subject-track) — new section

    @property
    def data_dir(self) -> Path:
        """Get the resolved data directory path."""
        # Check for environment variable override
        if "CLIPPER_DATA_DIR" in os.environ:
            return Path(os.environ["CLIPPER_DATA_DIR"])
        else:
            return Path(self.paths.data_dir)

    @property
    def resolved_data_dir(self) -> Path:
        """Get the resolved data directory path."""
        return self.data_dir.resolve()

    @classmethod
    def load_config(cls) -> 'Config':
        """Load configuration from file and environment.

        2026-12-08 (HDD migration), two fixes:
        1. `config.yaml` in the CWD is now ACTUALLY READ (it was decorative
           before — no code loaded it, so YAML edits changed nothing).
           Precedence: code defaults < config.yaml < the `CLIPPER_DATA_DIR`
           env override (pre-existing `data_dir` property behavior).
        2. The storage root is health-gated — an unmounted `/mnt/*` drive or
           an unwritable root answers a typed `StorageError` here (the one
           gate CLI / worker / web / download all pass through), replacing
           the old silent `except Exception: pass`.
        """
        overrides: dict = {}
        # 2026-12-09 (web-ctl incident): CWD-relative ONLY meant `clipup`
        # from any other directory served with code defaults — wrong
        # data_dir, wrong pidfile, orphaned dashboards. Precedence is now
        # CWD config.yaml > repo-root config.yaml (package's parents[2])
        # > env. The daemon child inherits the caller's CWD, so this is
        # what makes the shell aliases location-independent.
        yaml_path = Path("config.yaml")
        if not yaml_path.is_file():
            repo_yaml = Path(__file__).resolve().parents[2] / "config.yaml"
            if repo_yaml.is_file():
                yaml_path = repo_yaml
        if yaml_path.is_file():
            loaded = yaml.safe_load(yaml_path.read_text()) or {}
            if isinstance(loaded, dict):
                overrides = loaded
        # M13: CLIPPER_WEB_AUTH is an explicit ENV override that beats
        # config.yaml (live-verify 2026-12-08 caught `web.auth: false` in
        # the yaml silencing the env knob — same precedence idea as
        # CLIPPER_DATA_DIR above).
        web_env = os.environ.get("CLIPPER_WEB_AUTH")
        if web_env is not None:
            web_section = dict(overrides.get("web") or {})
            web_section["auth"] = web_env.strip().lower() in (
                "1", "true", "yes", "on",
            )
            overrides["web"] = web_section
        config = cls(**overrides)
        root = config.resolved_data_dir

        problem = storage_root_problem(root)
        if problem:
            raise StorageError(problem)

        try:
            root.mkdir(parents=True, exist_ok=True)
            for sub in ("jobs", "clips", "stages", "run", "logs"):
                (root / sub).mkdir(exist_ok=True)
        except OSError as e:
            raise StorageError(
                f"storage root {root} is not usable: {e}"
            ) from e

        return config
