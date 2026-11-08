"""Turn (request, option) rows into a heterogeneous graph for the GNN.

One graph per call; rows from several terms become separate components, because every node is
keyed by its term. Node types and the features each carries:

    student   class level, major
    request   submission time, requests this term, petition, notes, error type, term type
    section   section number, timing, days, capacity, room capacity and slack; NEW and OTHER
              options are extra section nodes (one per course) with is_new / is_other set
    course    course level, sections of the course, lab

Edges (each with its reverse, so information flows both ways):

    student -makes-> request
    request -candidate-> section     one per option row; edge_attr = the per-option features
    section -of-> course
    request -asks-> course
    student -registered-> section    optional, synthetic request-time schedules only

The GNN scores the request -candidate-> section edges. Labels never enter the graph: they are
returned beside it in TermGraph.y, so message passing cannot see them.

    python -m src.graph      # builds the real dev and synthetic graphs and prints a summary
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import HeteroData

from src.data import DAYS, NEW, OTHER

# ---- Which option-row column feeds which part of the graph ------------------
STUDENT_NUM, STUDENT_CAT = ["class_level"], ["major"]
REQUEST_NUM = ["hours_since_form_open", "requests_this_term"]
REQUEST_BOOL = ["has_petition", "is_cross_listed", "has_student_note", "note_time_conflict",
                "note_graduating", "note_focus_area"]
REQUEST_CAT = ["error_type", "term_type"]
SECTION_NUM = ["section", "start_minute", "duration", "capacity", "room_capacity", "room_slack"]
SECTION_BOOL = [f"day_{d}" for d in DAYS]
COURSE_NUM, COURSE_BOOL = ["course_level", "sections_of_course"], ["is_lab"]
EDGE_NUM = ["clash_minutes", "earlier_requests_for_section", "demand_pressure"]
EDGE_BOOL = ["is_requested_section"]
LOG1P = {"hours_since_form_open", "earlier_requests_for_section", "clash_minutes"}  # long tails

NUMERIC = STUDENT_NUM + REQUEST_NUM + SECTION_NUM + COURSE_NUM + EDGE_NUM
CATEGORICAL = STUDENT_CAT + REQUEST_CAT
USED = set(NUMERIC + CATEGORICAL + REQUEST_BOOL + SECTION_BOOL + COURSE_BOOL + EDGE_BOOL)
# Instructor and course name are left out: identities that do not carry over to a new term.

EDGE_TYPES = [
    ("student", "makes", "request"),
    ("request", "candidate", "section"),
    ("section", "of", "course"),
    ("request", "asks", "course"),
]
REVERSE = {"makes": "made_by", "candidate": "candidate_of", "of": "has_section", "asks": "asked_by"}
REVERSE["registered"] = "has_student"


class Encoder:
    """Scales numeric columns and one-hot encodes categorical ones, with statistics taken from
    the training rows only. Every numeric column also gets a missing flag (NaN -> 0, flag 1)."""

    def fit(self, rows: pd.DataFrame) -> "Encoder":
        self.mean, self.std, self.vocab = {}, {}, {}
        for col in NUMERIC:
            x = self._raw(rows, col)
            self.mean[col] = float(np.nanmean(x)) if np.isfinite(x).any() else 0.0
            std = float(np.nanstd(x)) if np.isfinite(x).any() else 0.0
            self.std[col] = std if std > 0 else 1.0
        for col in CATEGORICAL:
            self.vocab[col] = sorted(rows[col].dropna().astype(str).unique())
        return self

    @staticmethod
    def _raw(rows: pd.DataFrame, col: str) -> np.ndarray:
        x = pd.to_numeric(rows[col], errors="coerce").to_numpy(dtype=float)
        return np.log1p(np.clip(x, 0, None)) if col in LOG1P else x

    def block(self, rows: pd.DataFrame, num=(), boolean=(), cat=()) -> np.ndarray:
        """Feature matrix for `rows`: scaled numerics, their missing flags, booleans, one-hots."""
        parts = []
        for col in num:
            x = (self._raw(rows, col) - self.mean[col]) / self.std[col]
            missing = ~np.isfinite(x)
            parts += [np.where(missing, 0.0, x), missing.astype(float)]
        for col in boolean:
            parts.append(pd.to_numeric(rows[col], errors="coerce").fillna(0).to_numpy(dtype=float))
        for col in cat:
            values = rows[col].astype(str).to_numpy()
            parts += [(values == v).astype(float) for v in self.vocab[col]]  # unseen -> all zeros
        return np.column_stack(parts) if parts else np.zeros((len(rows), 0))


@dataclass
class TermGraph:
    data: HeteroData       # node features and edges, no labels
    rows: pd.Index         # option-row index of each candidate edge, to map scores back
    request: torch.Tensor  # request node of each candidate edge (to compare a request's options)
    y: torch.Tensor        # label of each candidate edge: 1 chosen, 0 not, -1 unknown


def build_graph(
    options: pd.DataFrame, encoder: Encoder, *, registrations: pd.DataFrame | None = None,
) -> TermGraph:
    """Graph of option rows, optionally with the synthetic suite's full opening schedules.

    Real final schedules must never be passed as GNN inputs. This optional adapter currently
    accepts synthetic registrations only; actual request-time history needs a separate adapter.
    """
    o = options.copy()
    term = o.term_code.astype(str)
    course = o.course.astype(str)
    crn = o.candidate_crn.astype(str)
    o["_student"] = term + "|" + o.student.astype(str)
    o["_request"] = o.request_id.astype(str)
    o["_course"] = term + "|" + course
    # NEW and OTHER do not exist yet, so each course gets its own NEW / OTHER section node
    o["_section"] = np.where(crn.isin([NEW, OTHER]), term + "|" + crn + ":" + course, term + "|" + crn)
    o["_is_new"] = crn.eq(NEW).astype(float)
    o["_is_other"] = crn.eq(OTHER).astype(float)

    nodes = {}  # node type -> first option row of each node, in node order
    for kind, key in [("student", "_student"), ("request", "_request"),
                      ("section", "_section"), ("course", "_course")]:
        nodes[kind] = o.drop_duplicates(key).set_index(key, drop=False)
    registered = None
    if registrations is not None:
        if "data_source" not in registrations or not registrations.data_source.eq("synthetic").all():
            raise ValueError("Graph registrations currently accept synthetic schedules only")
        if not o.data_source.eq("synthetic").all():
            raise ValueError("Synthetic schedules cannot be attached to real option rows")
        registered = registrations.copy()
        registered = registered[registered.term_code.astype(str).isin(set(term))]
        registered["_student"] = registered.term_code.astype(str) + "|" + registered.student.astype(str)
        registered["_section"] = registered.term_code.astype(str) + "|" + registered.crn.astype(str)
        registered = registered.drop_duplicates(["_student", "_section"])
        if not registered._section.isin(nodes["section"].index).all():
            raise ValueError("A registered section is missing from the option-row section inventory")
        extra = registered[~registered._student.isin(nodes["student"].index)]
        extra = extra.drop_duplicates("_student")
        if len(extra):
            nodes["student"] = nodes["student"][["_student", *STUDENT_NUM, *STUDENT_CAT]].copy()
            nodes["student"]["class_level"] = nodes["student"].class_level.astype(float)
            missing = pd.DataFrame({"_student": extra._student.to_numpy(),
                                    "class_level": np.nan, "major": "NA"}, index=extra._student)
            nodes["student"] = pd.concat([nodes["student"], missing])
    index = {kind: pd.Series(np.arange(len(df)), index=df.index) for kind, df in nodes.items()}

    data = HeteroData()
    data["student"].x = encoder.block(nodes["student"], STUDENT_NUM, (), STUDENT_CAT)
    data["request"].x = encoder.block(nodes["request"], REQUEST_NUM, REQUEST_BOOL, REQUEST_CAT)
    section = nodes["section"]
    data["section"].x = np.column_stack([
        encoder.block(section, SECTION_NUM, SECTION_BOOL),
        section[["_is_new", "_is_other"]].to_numpy(dtype=float),
    ])
    data["course"].x = encoder.block(nodes["course"], COURSE_NUM, COURSE_BOOL)

    def edges(src_kind, src_key, dst_kind, dst_key, rows):
        return np.vstack([index[src_kind][rows[src_key]].to_numpy(),
                          index[dst_kind][rows[dst_key]].to_numpy()])

    req = nodes["request"]
    pairs = {
        ("student", "makes", "request"): edges("student", "_student", "request", "_request", req),
        ("request", "candidate", "section"): edges("request", "_request", "section", "_section", o),
        ("section", "of", "course"): edges("section", "_section", "course", "_course", section),
        ("request", "asks", "course"): edges("request", "_request", "course", "_course", req),
    }
    if registered is not None:
        pairs["student", "registered", "section"] = edges(
            "student", "_student", "section", "_section", registered
        )
    edge_attr = encoder.block(o, EDGE_NUM, EDGE_BOOL)
    for (src, rel, dst), ei in pairs.items():
        data[src, rel, dst].edge_index = torch.as_tensor(ei, dtype=torch.long)
        data[dst, REVERSE[rel], src].edge_index = torch.as_tensor(ei[::-1].copy(), dtype=torch.long)
    for rel in ("candidate", "candidate_of"):
        store = data["request", rel, "section"] if rel == "candidate" else data["section", rel, "request"]
        store.edge_attr = torch.as_tensor(edge_attr, dtype=torch.float)
    for kind in nodes:
        data[kind].x = torch.as_tensor(data[kind].x, dtype=torch.float)

    label = o.label if "label" in o else pd.Series(np.nan, index=o.index)
    return TermGraph(
        data=data,
        rows=options.index,
        request=data["request", "candidate", "section"].edge_index[0],
        y=torch.as_tensor(pd.to_numeric(label, errors="coerce").fillna(-1).to_numpy(), dtype=torch.float),
    )


def summary(g: TermGraph) -> str:
    d = g.data
    lines = ["  nodes: " + "  ".join(f"{k} {d[k].num_nodes} x {d[k].x.shape[1]}" for k in d.node_types)]
    lines.append("  edges: " + "  ".join(f"{r} {d[s, r, t].num_edges}" for s, r, t in EDGE_TYPES))
    if ("student", "registered", "section") in d.edge_types:
        lines.append(f"  registration edges: {d['student', 'registered', 'section'].num_edges}")
    per_request = torch.bincount(g.request, minlength=d["request"].num_nodes).float()
    lines.append(f"  candidate edge features: {d['request', 'candidate', 'section'].edge_attr.shape[1]}"
                 f" | options per request: mean {per_request.mean():.2f}, max {int(per_request.max())}")
    lines.append(f"  labels: {int((g.y == 1).sum())} chosen, {int((g.y == 0).sum())} not, "
                 f"{int((g.y == -1).sum())} unknown")
    return "\n".join(lines)


if __name__ == "__main__":
    from src import config, data

    real = data.load_labelled([*config.DEV_TERMS, config.TEST_TERM])
    dev = real.subset(config.DEV_TERMS)
    encoder = Encoder().fit(dev.options)  # statistics from the dev terms only
    for t in config.DEV_TERMS:
        print(f"real {t}:\n{summary(build_graph(real.subset([t]).options, encoder))}")
    syn = data.load_synthetic_training("train")
    print(f"synthetic train:\n{summary(build_graph(syn.options, Encoder().fit(syn.options)))}")
