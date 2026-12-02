from pathlib import Path

import pytest

from secureshield_ai.services.model_path import resolve_gliner_model_path


def _create_checkpoint(path: Path) -> None:
    path.mkdir(parents=True)
    (path / "gliner_config.json").write_text("{}", encoding="utf-8")
    (path / "pytorch_model.bin").write_bytes(b"weights")


def test_resolves_relative_local_model_path(tmp_path: Path) -> None:
    project_dir = tmp_path / "project"
    model_dir = tmp_path / "models" / "gliner"
    project_dir.mkdir()
    _create_checkpoint(model_dir)

    resolved = resolve_gliner_model_path(project_dir, "../models/gliner")

    assert resolved == model_dir.resolve()


def test_rejects_directory_without_gliner_checkpoint_files(tmp_path: Path) -> None:
    model_dir = tmp_path / "not-a-gliner-checkpoint"
    model_dir.mkdir()

    with pytest.raises(FileNotFoundError, match="missing required files"):
        resolve_gliner_model_path(tmp_path, str(model_dir))


def test_rejects_undownloaded_git_lfs_weights(tmp_path: Path) -> None:
    model_dir = tmp_path / "lfs-pointer-checkpoint"
    _create_checkpoint(model_dir)
    (model_dir / "pytorch_model.bin").write_text(
        "version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 7\n",
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="Run git lfs pull"):
        resolve_gliner_model_path(tmp_path, str(model_dir))
