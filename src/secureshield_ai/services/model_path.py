from pathlib import Path

DEFAULT_MODEL_PATH = Path("../secureagentai/models/gliner_base")
_REQUIRED_FILES = ("gliner_config.json", "pytorch_model.bin")


def resolve_gliner_model_path(project_dir: Path, configured_path: str | None = None) -> Path:
    model_path = Path(configured_path or DEFAULT_MODEL_PATH).expanduser()
    if not model_path.is_absolute():
        model_path = project_dir / model_path
    model_path = model_path.resolve()

    missing_files = [name for name in _REQUIRED_FILES if not (model_path / name).is_file()]
    if missing_files:
        missing = ", ".join(missing_files)
        raise FileNotFoundError(
            f"GLiNER model directory {model_path} is missing required files: {missing}. "
            "Set GLINER_MODEL_PATH to the local GLiNER checkpoint directory."
        )

    with (model_path / "pytorch_model.bin").open("rb") as weights:
        if weights.read(64).startswith(b"version https://git-lfs.github.com/spec/v1"):
            raise RuntimeError(
                f"GLiNER weights at {model_path} are Git LFS pointers, not downloaded model data. "
                "Run git lfs pull in the model repository."
            )

    return model_path
