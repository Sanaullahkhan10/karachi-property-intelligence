from ablation_utils import ablation_verdict


def test_keep_when_removal_costs_enough_and_folds_agree():
    assert ablation_verdict(10.0, 10.8, 5) == "keep_feature"


def test_drop_when_loss_is_too_small():
    assert ablation_verdict(10.0, 10.3, 5) == "drop_feature"


def test_drop_when_too_few_folds_agree():
    assert ablation_verdict(10.0, 10.8, 3) == "drop_feature"


def test_drop_when_removal_helps():
    assert ablation_verdict(10.0, 9.5, 1) == "drop_feature"


def test_exact_limits_count():
    assert ablation_verdict(10.0, 10.5, 4) == "keep_feature"