"""Request-time schedule inputs, on small fabricated tables (no student data)."""
import numpy as np
import pandas as pd
import pytest

from capsis_model.evaluate import scorers
from capsis_model.schedules import PROVENANCE, SCHEDULE_FEATURES, load_schedules, schedule_features


def options():
    return pd.DataFrame(dict(
        term_code=[1, 1, 1, 1], student=["a", "a", "b", "b"], request_id=["r1", "r1", "r2", "r2"],
        course="EECE 310", option_id=["10", "NEW", "10", "NEW"], is_requested_section=[1, 0, 1, 0],
        label=[1, 0, 0, 1],
    ))


def copies(provenance=PROVENANCE):
    return pd.DataFrame(dict(term_code=["1", "1", "1"], student=["a", "c", "a"], crn=["10", "10", "77"],
                             schedule_provenance=provenance))


def test_schedule_columns_count_registered_requesters_and_keep_unknown_students_unknown():
    f = schedule_features(options(), copies())
    assert f["section_registered_requesters"].tolist()[0] == 2  # a and c sit in section 10
    assert np.isnan(f["section_registered_requesters"].iloc[1])  # a new section has no one yet
    assert f["student_registered_sections"].tolist()[:2] == [2, 2]
    assert f["student_registered_sections"].iloc[2:].isna().all()  # b has no known schedule


def test_only_the_request_time_copies_are_loaded(tmp_path):
    copies().to_csv(tmp_path / "schedules_without_granted_sections.csv", index=False)
    assert len(load_schedules(tmp_path)) == 3
    copies().drop(columns="schedule_provenance").to_csv(
        tmp_path / "schedules_without_granted_sections.csv", index=False)
    with pytest.raises(ValueError, match="request-time schedule copies"):
        load_schedules(tmp_path)


def test_schedule_inputs_reach_gb_graph_only():
    sc = {s.name: s for s in scorers(feature_set="transfer", catalogue_features=True,
                                     schedules=copies())}
    assert set(SCHEDULE_FEATURES) <= set(sc["gb_graph"].features)
    assert not set(SCHEDULE_FEATURES) & set(sc["gb_no_graph"].features)
    assert [s.name for s in scorers()] == ["rule_baseline", "gb_no_graph", "gb_graph"]  # default unchanged
