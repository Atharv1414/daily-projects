"""Saving and loading models, with a checksum so that a damaged file is refused and not trusted."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .model import Config, Dense, Linear, Model
from .packed import Packed
from .quantise import Scheme

VERSION = 1


class DamagedModel(Exception):
    """The file is not a model this version can trust."""


def _digest(arrays: dict[str, np.ndarray]) -> str:
    sha = hashlib.sha256()
    for name in sorted(arrays):
        sha.update(name.encode())
        sha.update(str(arrays[name].dtype).encode())
        sha.update(np.ascontiguousarray(arrays[name]).tobytes())
    return sha.hexdigest()


def save(model: Model, path: Path) -> int:
    """Write the model and return the size of the file."""
    packed = any(isinstance(x, Packed) for x in model.linears.values())
    arrays = {f"s/{k}": v.astype(np.float16) if packed else v for k, v in model.small.items()}
    layers: dict[str, dict[str, object]] = {}
    for name, layer in model.linears.items():
        if isinstance(layer, Packed):
            arrays |= {f"q/{name}": layer.data, f"c/{name}": layer.scale, f"z/{name}": layer.zero}
            layers[name] = {
                "bits": layer.scheme.bits,
                "group": layer.scheme.group,
                "shape": layer.shape,
            }
        elif isinstance(layer, Dense):
            arrays[f"w/{name}"] = layer.weight
            layers[name] = {}
        else:
            raise TypeError(f"Cannot save {type(layer).__name__}")
    header = {
        "version": VERSION,
        "config": model.config.as_dict(),
        "layers": layers,
        "sha256": _digest(arrays),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, header=np.frombuffer(json.dumps(header).encode(), np.uint8), **arrays)
    return path.stat().st_size


def load(path: Path, keep: bool = True) -> Model:
    try:
        with np.load(path, allow_pickle=False) as file:
            arrays = {k: file[k] for k in file.files if k != "header"}
            header = json.loads(file["header"].tobytes())
    except (OSError, ValueError, KeyError, EOFError) as error:
        raise DamagedModel(f"{path.name} is not a readable model") from error
    except Exception as error:  # zipfile raises its own types for a cut-off file
        raise DamagedModel(f"{path.name} is damaged") from error
    if header.get("version") != VERSION:
        raise DamagedModel(f"{path.name} is version {header.get('version')}, not {VERSION}")
    if header["sha256"] != _digest(arrays):
        raise DamagedModel(f"{path.name} does not match its checksum")

    linears: dict[str, Linear] = {}
    for name, info in header["layers"].items():
        if info:
            scheme = Scheme(info["bits"], info["group"])
            rows, columns = info["shape"]
            linears[name] = Packed(
                arrays[f"q/{name}"],
                arrays[f"c/{name}"],
                arrays[f"z/{name}"],
                (rows, columns),
                scheme,
                keep,
            )
        else:
            linears[name] = Dense(arrays[f"w/{name}"])
    small = {k[2:]: v.astype(np.float32) for k, v in arrays.items() if k.startswith("s/")}
    return Model(Config(**header["config"]), small, linears)
