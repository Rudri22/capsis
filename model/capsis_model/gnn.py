"""Graph neural network scorer with exactly the same inputs as the gradient-boosting scorers.

Fair-comparison rule (Stage 2 protocol): the GNN reads the same feature columns as gb_graph
(features.feature_set), nothing else. Its only addition is the structure: which requests a
student made, which sections a request could go to and asked for, and which course a section
belongs to. All of it is known before any decision; labels never enter the graph.

Graph built from a model frame (one row per request x option):

    nodes     student, request, section (a CRN, or NEW per course), course; keyed by term
    edges     student -makes-> request, request -candidate-> section (one per row; edge
              features = the encoded feature columns), request -requests-> section (the
              section asked for), section -of-> course, request -asks-> course; each reversed
    node x    the mean of the encoded features of the rows that touch the node (a request's
              options, a section's candidate rows, a student's or course's rows): the same
              information, gathered where it applies

The scorer has the harness interface (fit / score). It is optionally initialised from weights
pretrained on synthetic data (src/gnn.py), then fine-tuned on the training rows, with early
stopping on 20% of the training students. Scoring builds the graph over the training rows plus
the rows to score, so held-out requests see the other requests of their term (as staff did).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch_geometric.data import HeteroData
from torch_geometric.nn import HeteroConv, SAGEConv
from torch_geometric.utils import scatter, softmax

from .features import CATEGORICAL, OPT_IN_CATEGORICAL, _norm_course
from .schedules import PROVENANCE as REQUEST_TIME

CAND = ("request", "candidate", "section")
REVERSE = {
    "makes": "made_by",
    "candidate": "candidate_of",
    "requests": "requested_by",
    "of": "has_section",
    "asks": "asked_by",
    "registered": "has_student",
}
# Fixed category lists, so synthetic pretraining and real fine-tuning share one input layout.
VOCAB = {
    "major": ["CCE", "ECE", "CSE"],
    "error_type": ["capacity", "class", "prereq", "major", "time_conflict", "section_closed"],
    "term_type": ["fall", "spring"],
}
DEFAULTS = {"hidden": 32, "layers": 2, "dropout": 0.3, "lr": 0.01, "weight_decay": 5e-4,
            "epochs": 200, "patience": 30}


class FeatureEncoder:
    """Standardised numeric columns with missing flags, booleans as 0/1, fixed one-hots. The
    output width depends only on the feature list, so pretrained weights fit any data."""

    def __init__(self, features):
        self.features = list(features)
        self.cats = [c for c in self.features if c in CATEGORICAL + OPT_IN_CATEGORICAL]
        self.nums = [c for c in self.features if c not in self.cats]

    def fit(self, frame: pd.DataFrame) -> FeatureEncoder:
        # Keep the established transfer-feature layout compatible with saved weights.
        # Course and days occur in the full feature set: learn their vocabulary from
        # training rows only, and reserve an explicit unseen-category indicator.
        self.vocab = {
            c: list(VOCAB[c]) if c in VOCAB else sorted(frame[c].astype(str).unique())
            for c in self.cats
        }
        x = frame[self.nums].apply(pd.to_numeric, errors="coerce")
        self.mean = x.mean().fillna(0.0)
        self.std = x.std().replace(0, 1).fillna(1.0)
        return self

    def transform(self, frame: pd.DataFrame) -> np.ndarray:
        x = frame[self.nums].apply(pd.to_numeric, errors="coerce")
        z = ((x - self.mean) / self.std).clip(-5, 5)
        parts = [z.fillna(0.0).to_numpy(), x.isna().to_numpy(dtype=float)]
        for c in self.cats:
            v = frame[c].astype(str).to_numpy()
            categories = self.vocab[c]
            encoded = [(v == k).astype(float) for k in categories]
            if c not in VOCAB:
                encoded.append((~np.isin(v, categories)).astype(float))
            parts.append(np.column_stack(encoded))
        return np.column_stack(parts).astype(np.float32)


@dataclass
class FeatureGraph:
    data: HeteroData
    request: torch.Tensor  # request node of each candidate edge
    y: torch.Tensor  # 1 chosen, 0 not, -1 unknown (never part of `data`)
    rows: pd.Index  # frame index of each candidate edge


def build_feature_graph(
    frame: pd.DataFrame, encoder: FeatureEncoder, registrations: pd.DataFrame | None = None
) -> FeatureGraph:
    """registrations: students' registered sections at request time, added as
    student -registered-> section edges, including students who made no request. Accepted only
    as synthetic schedules with synthetic rows, or as the request-time copies of real schedules
    (capsis_model.schedules, confirmed by the department) with real rows. Raw final schedules come
    after the decisions and are refused."""
    f = frame
    term = f["term_code"].astype(str)
    course = f["course"].map(_norm_course)
    oid = f["option_id"].astype(str)
    keys = {
        "student": term + "|" + f["student"].astype(str),
        "request": f["request_id"].astype(str),
        # NEW (and REJECT, when used) are not real sections: one node of each per course
        "section": np.where(oid.isin(["NEW", "REJECT"]), term + "|" + oid + ":" + course, term + "|" + oid),
        "course": term + "|" + course,
    }
    reg = None
    if registrations is not None:
        synthetic = "data_source" in registrations and registrations["data_source"].eq("synthetic").all()
        confirmed = ("schedule_provenance" in registrations
                     and registrations["schedule_provenance"].eq(REQUEST_TIME).all())
        if not (synthetic or confirmed):
            raise ValueError("only synthetic or request-time-copy schedules may enter the graph")
        rows_synthetic = "data_source" in f and f["data_source"].eq("synthetic").all()
        if synthetic and not rows_synthetic:
            raise ValueError("synthetic schedules cannot be attached to real option rows")
        if confirmed and "data_source" in f and f["data_source"].eq("synthetic").any():
            raise ValueError("real schedules cannot be attached to synthetic option rows")
        terms = set(term)
        r = registrations[registrations["term_code"].astype(str).isin(terms)]
        reg = (r["term_code"].astype(str) + "|" + r["student"].astype(str),
               r["term_code"].astype(str) + "|" + r["crn"].astype(str))
    idx = {k: pd.Index(pd.unique(np.asarray(v))) for k, v in keys.items()}
    if reg is not None:  # students who registered but made no request become nodes too
        idx["student"] = idx["student"].append(pd.Index(pd.unique(reg[0])).difference(idx["student"]))
    pos = {k: torch.as_tensor(idx[k].get_indexer(np.asarray(keys[k])), dtype=torch.long) for k in keys}
    e = torch.as_tensor(encoder.transform(f))

    data = HeteroData()
    for k in keys:  # node x: mean of the encoded rows touching the node
        data[k].x = scatter(e, pos[k], dim=0, dim_size=len(idx[k]), reduce="mean")

    def unique(src, dst):  # one edge per distinct pair
        return torch.unique(torch.stack([pos[src], pos[dst]]), dim=1)

    asked = torch.as_tensor(
        pd.to_numeric(f["is_requested_section"], errors="coerce").fillna(0).to_numpy() == 1
    )
    pairs = {
        ("student", "makes", "request"): unique("student", "request"),
        CAND: torch.stack([pos["request"], pos["section"]]),  # one per row, in row order
        ("request", "requests", "section"): torch.stack([pos["request"][asked], pos["section"][asked]]),
        ("section", "of", "course"): unique("section", "course"),
        ("request", "asks", "course"): unique("request", "course"),
    }
    if reg is not None:
        s, d = idx["student"].get_indexer(reg[0]), idx["section"].get_indexer(reg[1])
        ok = d >= 0  # registrations in sections that are options in this graph
        pairs["student", "registered", "section"] = torch.as_tensor(np.stack([s[ok], d[ok]]), dtype=torch.long)
    for (src, rel, dst), ei in pairs.items():
        data[src, rel, dst].edge_index = ei
        data[dst, REVERSE[rel], src].edge_index = ei.flip(0)
    data[CAND].edge_attr = e
    label = pd.to_numeric(f["label"], errors="coerce") if "label" in f else pd.Series(np.nan, index=f.index)
    return FeatureGraph(data, pos["request"], torch.as_tensor(label.fillna(-1).to_numpy(), dtype=torch.float), f.index)


class GNN(nn.Module):
    """Per-type input projection, rounds of heterogeneous GraphSAGE message passing with sum
    aggregation (a section can tell how many requests reach it) and residuals, then an MLP that
    scores each candidate edge from the request, the section and the edge's own features."""

    def __init__(self, in_dim: int, metadata, hidden: int, layers: int, dropout: float):
        super().__init__()
        node_types, edge_types = metadata
        self.proj = nn.ModuleDict({k: nn.Linear(in_dim, hidden) for k in node_types})
        self.convs = nn.ModuleList([
            HeteroConv({et: SAGEConv((hidden, hidden), hidden, aggr="sum") for et in edge_types}, aggr="sum")
            for _ in range(layers)
        ])
        self.drop = nn.Dropout(dropout)
        self.score = nn.Sequential(
            nn.Linear(2 * hidden + in_dim, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, 1)
        )

    def forward(self, g: FeatureGraph) -> torch.Tensor:
        d = g.data
        x = {k: self.proj[k](d[k].x).relu() for k in d.node_types}
        for conv in self.convs:
            h = conv(x, d.edge_index_dict)
            x = {k: x[k] + self.drop(h[k].relu()) if k in h else x[k] for k in x}
        src, dst = d[CAND].edge_index
        return self.score(torch.cat([x["request"][src], x["section"][dst], d[CAND].edge_attr], 1)).squeeze(-1)


def listwise_loss(logits, g: FeatureGraph, mask: torch.Tensor) -> torch.Tensor:
    """-log P(staff's option), a request's options competing in a softmax; requests with no
    chosen option (rejected) and requests outside `mask` are left out."""
    has = scatter((g.y == 1).float(), g.request, reduce="max") > 0
    keep = has[g.request] & mask[g.request]
    p = softmax(logits[keep], g.request[keep])
    return -torch.log(p[g.y[keep] == 1] + 1e-12).mean()


def student_split(frame: pd.DataFrame, share: float, seed: int) -> pd.Series:
    """request_id -> True for requests of a random `share` of the frame's students."""
    req = frame.drop_duplicates("request_id")
    studs = req["student"].astype(str).unique()
    held = set(np.random.default_rng(seed).choice(studs, size=max(1, int(len(studs) * share)), replace=False))
    return req.set_index("request_id")["student"].astype(str).isin(held)


def train_gnn(model, g: FeatureGraph, fit_mask, stop_mask, s: dict, log=None):
    opt = torch.optim.Adam(model.parameters(), lr=s["lr"], weight_decay=s["weight_decay"])
    best, best_state, wait = float("inf"), None, 0
    for epoch in range(1, s["epochs"] + 1):
        model.train()
        opt.zero_grad()
        loss = listwise_loss(model(g), g, fit_mask)
        loss.backward()
        opt.step()
        model.eval()
        with torch.no_grad():
            val = float(listwise_loss(model(g), g, stop_mask))
        if val < best - 1e-4:
            best, best_state, wait = val, {k: v.clone() for k, v in model.state_dict().items()}, 0
        else:
            wait += 1
        if log and (epoch % 20 == 0 or epoch == 1):
            log(f"  epoch {epoch:3d}  train loss {float(loss):.3f}  early-stop loss {val:.3f}")
        if wait >= s["patience"]:
            break
    model.load_state_dict(best_state)
    model.eval()
    return model


class GNNScorer:
    """Harness scorer: fit(frame) / score(frame), like GBScorer, on the same feature columns."""

    name = "gnn"

    def __init__(self, features, pretrained: str | None = None, seed: int = 0, settings=None, log=None,
                 registrations: pd.DataFrame | None = None):
        self.features = list(features)
        self.pretrained, self.seed, self.log = pretrained, seed, log
        self.registrations = registrations  # synthetic schedules only (see build_feature_graph)
        self.s = DEFAULTS | (settings or {})

    def _graph(self, frame):
        return build_feature_graph(frame, self.encoder_, self.registrations)

    def fit(self, frame: pd.DataFrame, weights=None):
        torch.manual_seed(self.seed)
        self.train_ = frame
        self.encoder_ = FeatureEncoder(self.features).fit(frame)
        state = None
        if self.pretrained:
            state = torch.load(self.pretrained, weights_only=False)
            if state["features"] != self.features:
                raise ValueError("pretrained GNN was trained on a different feature list")
            # The full feature set has learned categorical vocabularies. Reuse the
            # checkpoint's layout even when fine-tuning sees different course codes.
            if "categories" in state:
                self.encoder_.vocab = state["categories"]
        g = self._graph(frame)
        self.model_ = GNN(g.data[CAND].edge_attr.shape[1], g.data.metadata(), self.s["hidden"],
                          self.s["layers"], self.s["dropout"])
        if state is not None:
            self.model_.load_state_dict(state["state_dict"])
        held = student_split(frame, 0.2, self.seed)
        req = frame.drop_duplicates("request_id")["request_id"]
        stop = torch.as_tensor(req.map(held).to_numpy(dtype=bool))
        self.model_ = train_gnn(self.model_, g, ~stop, stop, self.s, self.log)
        return self

    def score(self, frame: pd.DataFrame) -> np.ndarray:
        """Probability of each option within its request (softmax over the request's options)."""
        key = lambda df: df["request_id"].astype(str) + "|" + df["option_id"].astype(str)  # noqa: E731
        context = self.train_[~key(self.train_).isin(set(key(frame)))]
        both = pd.concat([context, frame], ignore_index=True)
        both = both.assign(label=np.nan)  # labels never reach the graph; hidden here as well
        g = self._graph(both)
        with torch.no_grad():
            p = softmax(self.model_(g), g.request).numpy()
        return p[len(context) :]  # the frame's rows come last, in their order

    def save(self, path) -> None:
        torch.save({"state_dict": self.model_.state_dict(), "features": self.features,
                    "settings": self.s, "categories": self.encoder_.vocab}, path)


def per_request(scores: np.ndarray, frame: pd.DataFrame) -> np.ndarray:
    """Scores rescaled to sum to 1 over each request's options, so models share one scale."""
    s = pd.Series(np.clip(scores, 1e-9, None), index=frame.index)
    return (s / s.groupby(frame["request_id"]).transform("sum")).to_numpy()


class EnsembleScorer:
    """GB + graph features and the GNN, averaged with fixed weights (set before any result).

    The GNN part is itself the average of `gnn_seeds` independently trained GNNs, which removes
    most of its run-to-run instability. Same inputs as gb_graph; nothing is tuned on results."""

    name = "gb_gnn"

    def __init__(self, gb, features, pretrained=None, seed: int = 0, gnn_seeds: int = 3,
                 weight_gb: float = 0.5, registrations: pd.DataFrame | None = None):
        self.gb, self.weight_gb = gb, weight_gb
        self.gnns = [GNNScorer(features, pretrained=pretrained, seed=seed + 100 * i,
                               registrations=registrations)
                     for i in range(gnn_seeds)]

    def fit(self, frame: pd.DataFrame, weights=None):
        self.gb.fit(frame, weights=weights)
        for g in self.gnns:
            g.fit(frame)
        return self

    def score(self, frame: pd.DataFrame) -> np.ndarray:
        gb = per_request(self.gb.score(frame), frame)
        gnn = np.mean([per_request(g.score(frame), frame) for g in self.gnns], axis=0)
        return self.weight_gb * gb + (1 - self.weight_gb) * gnn
