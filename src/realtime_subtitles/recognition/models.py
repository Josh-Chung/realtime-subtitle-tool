"""The recognition models the app knows, read from models.toml (RE1, RE5)."""

import hashlib
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from realtime_subtitles.infra.paths import data_root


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
    kind: str  # transducer, sense_voice, vad or punctuation
    model_type: str
    feature_dim: int
    language_guess: str
    files: tuple[ModelFile, ...]
    punctuation: str = ""  # key of the punctuation model a candidate needs
    vad: str = ""  # key of the voice activity detector a candidate needs

    def path_of(self, folder: Path, role: str) -> Path:
        """Where the file with this role lives inside the model's folder."""
        return folder / next(file.local_name for file in self.files if file.role == role)


def _model_list() -> dict:
    return tomllib.loads(resources.files(__package__).joinpath("models.toml").read_text(encoding="utf-8"))


def model_keys() -> list[str]:
    """Every model in the list: candidates and the helper models they need."""
    return list(_model_list()["models"])


def shortlist() -> list[str]:
    """The PC test's candidates (RE3), the default first."""
    return list(_model_list()["shortlist"])


def load_model_spec(key: str | None = None) -> ModelSpec:
    """The named model, or the default one; an unknown name raises KeyError."""
    data = _model_list()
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
        model_type=entry.get("model_type", ""),
        feature_dim=entry.get("feature_dim", 0),
        language_guess=entry.get("language_guess", ""),
        files=tuple(ModelFile(**file) for file in entry["files"]),
        punctuation=entry.get("punctuation", ""),
        vad=entry.get("vad", ""),
    )


def model_dir(spec: ModelSpec) -> Path:
    """The model's folder inside the data folder, outside the app (RE5)."""
    return data_root() / "models" / spec.key


def check_files(spec: ModelSpec, folder: Path) -> list[str]:
    """Every problem with the model's files; empty when all match their pins (RE5).

    The size is compared first, since it is free; the SHA-256 then catches a
    file whose bytes changed but whose length did not.
    """
    problems = []
    for file in spec.files:
        path = folder / file.local_name
        if not path.is_file():
            problems.append(f"{file.local_name}: missing")
        elif (size := path.stat().st_size) != file.size:
            problems.append(f"{file.local_name}: {size} bytes, expected {file.size}")
        else:
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != file.sha256:
                    problems.append(f"{file.local_name}: SHA-256 does not match its pin")
    return problems
