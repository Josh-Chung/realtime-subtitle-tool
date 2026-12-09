"""The recognition models the app knows, read from models.toml (RE1, RE5)."""

import os
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


@dataclass(frozen=True)
class ModelFile:
    role: str  # encoder, decoder, joiner or tokens
    remote_path: str
    local_name: str
    size: int
    sha256: str


@dataclass(frozen=True)
class ModelSpec:
    key: str
    name: str
    license: str
    source: str
    revision: str
    kind: str
    model_type: str
    feature_dim: int
    language_guess: str
    files: tuple[ModelFile, ...]

    def path_of(self, folder: Path, role: str) -> Path:
        """Where the file with this role lives inside the model's folder."""
        return folder / next(file.local_name for file in self.files if file.role == role)


def load_model_spec(key: str | None = None) -> ModelSpec:
    """The named model, or the default one; an unknown name raises KeyError."""
    data = tomllib.loads(resources.files(__package__).joinpath("models.toml").read_text(encoding="utf-8"))
    key = key or data["default"]
    if key not in data["models"]:
        raise KeyError(f"unknown recognition model: {key}")
    entry = data["models"][key]
    return ModelSpec(
        key=key,
        name=entry["name"],
        license=entry["license"],
        source=entry["source"],
        revision=entry["revision"],
        kind=entry["kind"],
        model_type=entry["model_type"],
        feature_dim=entry["feature_dim"],
        language_guess=entry["language_guess"],
        files=tuple(ModelFile(**file) for file in entry["files"]),
    )


def model_dir(spec: ModelSpec) -> Path:
    """The model's folder in the user's own profile, outside the app (RE5)."""
    return Path(os.environ["LOCALAPPDATA"]) / "RealtimeSubtitles" / "models" / spec.key
