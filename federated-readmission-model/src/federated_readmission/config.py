"""Settings, all in one place. Values were chosen on development seeds, never on reported ones."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DataConfig:
    seed: int = 2026
    trusts: int = 12
    joiners: int = 2
    """Trusts that take no part in training, to test the model somewhere new."""
    scale: float = 1.0
    """Multiplies every trust's size. Tests use a small value."""


@dataclass(frozen=True)
class FederatedConfig:
    rounds: int = 60
    local_epochs: int = 1
    batch_size: int = 128
    learning_rate: float = 0.08
    weight_decay: float = 1e-4
    proximal: float = 0.0
    """FedProx term: pulls each trust's local model back towards the shared one."""
    participation: float = 1.0
    """Chance that a trust is online in a round."""
    secure: bool = False
    """Run the full secure-aggregation protocol. The result is identical, only slower."""


@dataclass(frozen=True)
class PrivacyConfig:
    epsilon: float = 1.0
    delta: float = 1e-6
    steps: int = 300
    sampling_rate: float = 0.05
    clip: float = 2.0
    learning_rate: float = 5.0
    momentum: float = 0.9
    min_trusts: int = 8
    """Noise is sized so that this many trusts together add enough of it."""


@dataclass(frozen=True)
class ModelConfig:
    hidden: int = 24
    seed: int = 0


@dataclass(frozen=True)
class ExperimentConfig:
    data: DataConfig = field(default_factory=DataConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    federated: FederatedConfig = field(default_factory=FederatedConfig)
    privacy: PrivacyConfig = field(default_factory=PrivacyConfig)
