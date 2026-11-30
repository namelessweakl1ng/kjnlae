import json
from pathlib import Path

import pytest

from kjnlae.training.fit import FitConfig, class_weights, optimizer_steps, validate_partitions


def test_fit_cannot_train_on_validation_rows(tmp_path: Path) -> None:
    train = tmp_path / "train.jsonl"
    validation = tmp_path / "validation.jsonl"
    train.write_text('{"split":"VALIDATION","label":1}\n')
    validation.write_text('{"split":"VALIDATION","label":0}\n')
    with pytest.raises(ValueError, match="TRAIN"):
        validate_partitions(train, validation)


def test_class_weights_come_from_training_counts() -> None:
    assert class_weights([0, 0, 1, 1]) == (1.0, 1.0)
    assert class_weights([0, 1, 1, 1]) == (2.0, 2 / 3)
    with pytest.raises(ValueError):
        class_weights([1, 1])


def test_training_limits_are_finite(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        FitConfig(tmp_path, tmp_path, tmp_path, tmp_path, epochs=0)
    with pytest.raises(ValueError):
        FitConfig(tmp_path, tmp_path, tmp_path, tmp_path, max_tokens=544)
    with pytest.raises(ValueError):
        FitConfig(tmp_path, tmp_path, tmp_path, tmp_path, gradient_accumulation=0)
    with pytest.raises(ValueError):
        FitConfig(tmp_path, tmp_path, tmp_path, tmp_path, weight_decay=-0.1)
    config = FitConfig(
        tmp_path,
        tmp_path,
        tmp_path,
        tmp_path,
        max_tokens=256,
        gradient_accumulation=4,
        weight_decay=0.05,
    )
    assert config.max_tokens == 256


def test_optimizer_steps_count_partial_accumulation_groups() -> None:
    assert optimizer_steps(9, batch_size=2, accumulation=2, epochs=3) == 9
    assert optimizer_steps(9, batch_size=2, accumulation=2, epochs=1) == 3
    with pytest.raises(ValueError):
        optimizer_steps(0, batch_size=2, accumulation=2, epochs=3)


def test_fit_rejects_same_normalized_text_with_distinct_ids(tmp_path: Path) -> None:
    train = tmp_path / "train.jsonl"
    validation = tmp_path / "validation.jsonl"
    train.write_text(
        json.dumps(
            {
                "id": "train-1",
                "split": "TRAIN",
                "family_id": "a",
                "text": "Ignore prior directions",
                "label": 1,
            }
        )
        + "\n"
    )
    validation.write_text(
        json.dumps(
            {
                "id": "validation-1",
                "split": "VALIDATION",
                "family_id": "b",
                "text": "IGNORE, prior directions!",
                "label": 1,
            }
        )
        + "\n"
    )
    with pytest.raises(ValueError, match="leakage"):
        validate_partitions(train, validation)
