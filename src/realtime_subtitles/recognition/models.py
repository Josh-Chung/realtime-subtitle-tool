"""The recognition models the app knows, read from models.toml (RE1, RE5)."""

import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from realtime_subtitles.infra import pinned
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.infra.pinned import PinnedFile

HUGGING_FACE = "https://huggingface.co/"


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
    """Every problem with the model's files; empty when all match their pins (RE5, infra/pinned.py)."""
    return pinned.problems([PinnedFile(file.local_name, "", file.size, file.sha256) for file in spec.files], folder)


def download_files(spec: ModelSpec) -> list[PinnedFile]:
    """The model's files with the address each downloads from, at the pinned revision (RE5, PK3).

    A Hugging Face model comes from its repository at the pinned commit; a
    model published as one release file comes from that file. A model inside
    an archive cannot be fetched file by file, so it is refused by name.
    """
    if spec.source.startswith(HUGGING_FACE):
        urls = [f"{spec.source}/resolve/{spec.revision}/{file.remote_path}" for file in spec.files]
    elif len(spec.files) == 1 and spec.source.endswith("/" + spec.files[0].remote_path):
        urls = [spec.source]
    else:
        raise ValueError(f"{spec.name} comes inside an archive, which the app cannot download yet")
    return [PinnedFile(file.local_name, url, file.size, file.sha256) for file, url in zip(spec.files, urls)]
