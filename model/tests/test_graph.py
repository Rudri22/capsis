"""Graph construction for the GNN, on synthetic data only (no real student records)."""

import numpy as np
import torch
from torch_geometric.nn import SAGEConv, to_hetero

from src.data import load_synthetic_training
from src.graph import USED, Encoder, build_graph

LEAKAGE = {"label", "label_source", "label_confidence", "train_default", "student_in_schedule_file",
           "outcome", "target_crn", "data_source", "synthetic_scenario", "synthetic_split"}


def _graph(split="train"):
    train = load_synthetic_training("train")
    rows = train if split == "train" else load_synthetic_training(split)
    return rows.options, build_graph(rows.options, Encoder().fit(train.options))


def test_one_candidate_edge_per_option_row_in_order():
    opts, g = _graph()
    ei = g.data["request", "candidate", "section"].edge_index
    assert ei.shape[1] == len(opts)
    assert list(g.rows) == list(opts.index)
    assert torch.equal(g.request, ei[0])
    assert np.array_equal(g.y.numpy(), opts.label.to_numpy(dtype=float))


def test_every_request_has_exactly_one_new_option():
    opts, g = _graph()
    ei = g.data["request", "candidate", "section"].edge_index
    is_new = g.data["section"].x[ei[1], -2] == 1
    per_request = torch.bincount(ei[0][is_new], minlength=g.data["request"].num_nodes)
    assert (per_request == 1).all()


def test_labels_and_post_decision_columns_never_feed_the_graph():
    assert not USED & LEAKAGE
    _, g = _graph()
    for store in g.data.stores:
        assert "y" not in store and "edge_label" not in store


def test_reverse_edges_mirror_forward_edges():
    _, g = _graph()
    fwd = g.data["request", "candidate", "section"]
    rev = g.data["section", "candidate_of", "request"]
    assert torch.equal(fwd.edge_index.flip(0), rev.edge_index)
    assert torch.equal(fwd.edge_attr, rev.edge_attr)


def test_validation_split_uses_training_scales_and_features_are_finite():
    _, g = _graph("validation")
    for kind in g.data.node_types:
        assert torch.isfinite(g.data[kind].x).all()
    assert torch.isfinite(g.data["request", "candidate", "section"].edge_attr).all()


def test_heterogeneous_graphsage_runs_on_the_graph():
    _, g = _graph()

    class Encoder2(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.c1, self.c2 = SAGEConv((-1, -1), 16), SAGEConv((-1, -1), 16)

        def forward(self, x, edge_index):
            return self.c2(self.c1(x, edge_index).relu(), edge_index)

    model = to_hetero(Encoder2(), g.data.metadata(), aggr="sum")
    out = model(g.data.x_dict, g.data.edge_index_dict)
    assert out["request"].shape == (g.data["request"].num_nodes, 16)
    assert out["section"].shape == (g.data["section"].num_nodes, 16)
