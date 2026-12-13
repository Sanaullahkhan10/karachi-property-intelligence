"""Helpers for the commercial_title ablation test (step 5.9f)."""

FEATURE = "commercial_title"

# The feature stays only if removing it clears both bars. They were set before the first run.
MIN_LOSS_POINTS = 0.5
MIN_FOLD_WINS = 4


def ablation_verdict(full_error, reduced_error, full_wins):
    """Say if the feature earns its place.

    full_error: median APE with the feature, reduced_error: median APE without it (percent).
    full_wins: number of folds where the model with the feature has the lower error.
    The feature stays only if removing it costs MIN_LOSS_POINTS or more and the full model
    wins at least MIN_FOLD_WINS folds. Otherwise it is dropped (simpler model).
    """
    loss = reduced_error - full_error
    if loss >= MIN_LOSS_POINTS and full_wins >= MIN_FOLD_WINS:
        return "keep_feature"
    return "drop_feature"