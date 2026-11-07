"""GNN on synthetic data only (never reads the real clean data)."""
import numpy as np

from capsis_model.evaluate import scorers
from capsis_model.gnn import CAND, FeatureEncoder, GNNScorer, build_feature_graph
from src import data
from src.gnn import FEATURES, GRAPH, planted_labels, synthetic_frame


def _frame():
    frame, _ = synthetic_frame("train", "planted")
    return frame


def test_planted_rule_picks_one_option_and_reuses_its_threshold():
    opt = data.load_synthetic_training("train").options.copy()
    opt, threshold = planted_labels(opt)
    assert opt.groupby("request_id").label.sum().eq(1).all()
    val = data.load_synthetic_training("validation").options.copy()
    assert planted_labels(val, threshold)[1] == threshold


def test_gnn_reads_exactly_the_gb_graph_features():
    frame = _frame()
    assert set(GRAPH) <= set(FEATURES) and len(FEATURES) == 43
    assert not frame[FEATURES].isna().all().any()  # every input column is computed for synthetic rows
    enc = FeatureEncoder(FEATURES).fit(frame)
    g = build_feature_graph(frame, enc)
    width = g.data[CAND].edge_attr.shape[1]
    assert all(g.data[k].x.shape[1] == width for k in g.data.node_types)  # node x = same columns
    assert g.data[CAND].num_edges == len(frame)
    asked = g.data["request", "requests", "section"].edge_index
    assert asked.shape[1] == frame.request_id.nunique()
    for store in g.data.stores:
        assert "y" not in store and "label" not in store


def test_gnn_scorer_fits_and_scores_like_the_other_scorers():
    frame = _frame()
    held = frame.request_id.isin(frame.request_id.unique()[:50])
    sc = GNNScorer(FEATURES, settings={"epochs": 5})
    sc.fit(frame[~held])
    p = sc.score(frame[held])
    assert p.shape == (int(held.sum()),) and np.isfinite(p).all()
    sums = frame[held].assign(p=p).groupby("request_id").p.sum()
    assert np.allclose(sums, 1.0, atol=1e-5)  # probabilities within each request


def test_harness_adds_the_gnn_only_when_asked():
    assert [s.name for s in scorers()] == ["rule_baseline", "gb_no_graph", "gb_graph"]
    names = [s.name for s in scorers(feature_set="transfer", catalogue_features=True, gnn="scratch")]
    assert names[-1] == "gnn"


def test_gnn_without_graph_columns_reads_plain_gb_inputs():
    sc = scorers(feature_set="transfer", catalogue_features=True, gnn="scratch", gnn_inputs="no-graph")
    by = {s.name: s for s in sc}
    assert by["gnn"].features == by["gb_no_graph"].features
    assert len(by["gnn"].features) == len(by["gb_graph"].features) - len(GRAPH)


def test_ensemble_averages_gb_and_gnn_per_request():
    from capsis_model.gnn import EnsembleScorer
    from capsis_model.scorers import GBScorer

    frame = _frame()
    held = frame.request_id.isin(frame.request_id.unique()[:50])
    ens = EnsembleScorer(GBScorer(features=FEATURES, name="gb_graph"), FEATURES, gnn_seeds=2)
    for g in ens.gnns:
        g.s["epochs"] = 3
    ens.fit(frame[~held])
    p = ens.score(frame[held])
    sums = frame[held].assign(p=p).groupby("request_id").p.sum()
    assert np.allclose(sums, 1.0, atol=1e-5)
    names = [s.name for s in scorers(feature_set="transfer", catalogue_features=True,
                                       gnn="scratch", ensemble=True)]
    assert names[-2:] == ["gnn", "gb_gnn"]


def test_reject_option_gives_every_request_one_correct_choice():
    from src.gnn import REJECT_FLAG, add_reject_option, reject_metrics

    frame = add_reject_option(_frame())
    assert frame.groupby("request_id").label.sum().eq(1).all()
    rej = frame[frame.option_id == "REJECT"]
    assert len(rej) == frame.request_id.nunique() and rej[REJECT_FLAG].eq(1).all()
    assert reject_metrics(frame.label.to_numpy(float), frame)["exact"] == 100.0
