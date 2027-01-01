"""Check inference and optionally evaluate labeled held-out clips, one at a time."""

import argparse
import json
import math
import shutil
import tempfile
from pathlib import Path

LABELS = ("confident", "unconfident")


def metrics(pairs):
    matrix = [[0, 0], [0, 0]]
    for truth, predicted in pairs:
        matrix[LABELS.index(truth)][LABELS.index(predicted)] += 1
    if not all(sum(row) for row in matrix):
        raise ValueError("Include at least one independent example from each class.")
    correct = sum(matrix[i][i] for i in (0, 1))
    count = sum(map(sum, matrix))
    f1 = [
        2 * matrix[i][i] / (sum(matrix[i]) + sum(row[i] for row in matrix))
        for i in (0, 1)
    ]
    return dict(
        clips=count,
        accuracy=correct / count,
        macro_f1=sum(f1) / 2,
        labels=LABELS,
        rows_actual_columns_predicted=matrix,
    )


def run(root):
    import torch
    from Audiotest import predictor_instance as model

    if model.model is None:
        raise RuntimeError("Model weights did not load.")
    with torch.no_grad():
        out = model.model(torch.zeros((1, 40), device=model.device))
        if (
            tuple(out.shape) != (1, 2)
            or not torch.isfinite(out).all()
            or not math.isclose(out.sum().item(), 1, abs_tol=1e-5)
        ):
            raise RuntimeError("Invalid output for a 40-feature input.")
    print("Weights and output shape passed. This check does not measure accuracy.")
    if root is None:
        return
    pairs = []
    with tempfile.TemporaryDirectory() as temp:
        for label in LABELS:
            for file in sorted((root / label).glob("*.wav")):
                shutil.copyfile(file, Path(temp) / "clip.wav")
                prediction = model.predict(temp)
                if prediction["prediction"] not in LABELS:
                    raise RuntimeError(f"Unable to evaluate {file.name}")
                pairs.append((label, prediction["prediction"]))
    print(json.dumps(metrics(pairs), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path)
    run(parser.parse_args().root)
