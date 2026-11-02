"""Small synthetic regression cases for PR #46's input boundaries and full features."""

import numpy as np
import pandas as pd
import pytest
import torch

from capsis_model.features import feature_set
from capsis_model.gnn import CAND, VOCAB, FeatureEncoder, GNNScorer, build_feature_graph


def frame():
    features, _ = feature_set("full")
    rows = []
    for i in range(6):
        for j in range(2):
            row = dict.fromkeys(features, 0.0)
            row.update(term_code="SYN-1", student=f"SYN-{i}", request_id=f"r{i}",
                       course="EECE 310", days="MWF" if j == 0 else "TR", major="CCE",
                       error_type="capacity", term_type="fall", option_id=str(10 + j),
                       is_requested_section=int(j == 0), label=int(j == 0),
                       data_source="synthetic")
            rows.append(row)
    return pd.DataFrame(rows)


@pytest.mark.parametrize("provenance", [None, "real", "", "synthetic"])
def test_schedule_edges_require_synthetic_registration_and_option_provenance(provenance):
    f = frame()
    reg = pd.DataFrame(dict(term_code=["SYN-1"], student=["SYN-0"], crn=["10"]))
    if provenance is not None:
        reg["data_source"] = provenance
    enc = FeatureEncoder(["is_requested_section"]).fit(f)
    if provenance != "synthetic":
        with pytest.raises(ValueError, match="only synthetic"):
            build_feature_graph(f, enc, reg)
    else:
        graph = build_feature_graph(f, enc, reg)
        assert graph.data["student", "registered", "section"].edge_index.shape[1] == 1
        for options in [f.drop(columns="data_source"), f.assign(data_source="real")]:
            with pytest.raises(ValueError, match="real option rows"):
                build_feature_graph(options, enc, reg)


def test_full_categories_are_encoded_and_unseen_values_do_not_refit():
    f = frame()
    enc = FeatureEncoder(["course", "days", "is_requested_section"]).fit(f)
    original = enc.transform(f)
    changed = enc.transform(f.assign(course="UNSEEN 100", days="R"))
    assert np.isfinite(changed).all()
    assert original.shape == changed.shape
    assert not np.array_equal(original, changed)
    assert enc.vocab["course"] == ["EECE 310"]
    assert enc.vocab["days"] == ["MWF", "TR"]


def test_transfer_encoding_retains_legacy_checkpoint_layout():
    f = frame()
    features, _ = feature_set("transfer", catalogue=True)
    for key in features:
        if key not in f:
            f[key] = 0.0
    enc = FeatureEncoder(features).fit(f)
    actual = enc.transform(f)
    numeric = f[enc.nums].apply(pd.to_numeric, errors="coerce")
    parts = [((numeric - enc.mean) / enc.std).clip(-5, 5).fillna(0).to_numpy(),
             numeric.isna().to_numpy(dtype=float)]
    for key in enc.cats:
        parts.append(np.column_stack([(f[key].astype(str).to_numpy() == v).astype(float)
                                      for v in VOCAB[key]]))
    np.testing.assert_array_equal(actual, np.column_stack(parts).astype(np.float32))


def test_default_gnn_full_features_fit_score_and_checkpoint_roundtrip(tmp_path):
    f = frame()
    features, _ = feature_set("full")
    settings = {"epochs": 2, "hidden": 8, "layers": 1}
    scorer = GNNScorer(features, settings=settings).fit(f)
    scores = scorer.score(f)
    assert np.isfinite(scores).all()
    np.testing.assert_allclose(f.assign(p=scores).groupby("request_id").p.sum(), 1, atol=1e-6)
    checkpoint = tmp_path / "gnn.pt"
    scorer.save(checkpoint)
    saved = torch.load(checkpoint, weights_only=False)
    assert saved["categories"]["course"] == ["EECE 310"]
    # Different fine-tuning vocabulary must keep the original model's input width.
    resumed = GNNScorer(features, pretrained=checkpoint, settings=settings).fit(
        f.assign(course="EECE 320", days="MW")
    )
    assert resumed.encoder_.vocab == scorer.encoder_.vocab
    assert np.isfinite(resumed.score(f)).all()
    assert resumed._graph(f).data[CAND].edge_attr.shape[1] == scorer._graph(f).data[CAND].edge_attr.shape[1]
