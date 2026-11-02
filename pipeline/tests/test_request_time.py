import pandas as pd

from capsis_data.request_time import reconstruct


def sample():
    req = pd.DataFrame([
        dict(term_code="1", student="S-a", request_id="r1", course="EECE 310",
             cross_listed_as="EECE 610", start_time="2025-01-01"),
        dict(term_code="1", student="S-a", request_id="r2", course="EECE 320"),
        dict(term_code="2", student="S-a", request_id="r3", course="EECE 400"),
        dict(term_code="1", student="S-missing", request_id="r4", course="EECE 310"),
    ])
    dec = pd.DataFrame([
        dict(term_code="1", student="S-a", placed_crn="10", outcome="placed_requested"),
        dict(term_code="1", student="S-a", placed_crn="20", outcome="placed_alternative"),
        dict(term_code="1", student="S-a", placed_crn="99", outcome="placed_alternative"),
        dict(term_code="1", student="S-a", placed_crn="11", outcome="already_registered"),
    ])
    enr = pd.DataFrame([
        dict(term_code="1", student="S-a", course=course, crn=crn)
        for course, crn in [("EECE 310", "10"), ("EECE 610", "11"), ("EECE 320", "20"),
                            ("EECE 450", "99"), ("MATH 201", "50"), ("MATH 201", "50")]
    ] + [dict(term_code="2", student="S-a", course="EECE 310", crn="10")])
    meetings = enr.assign(days="MW", start_minute="600", end_minute="650")
    sections = enr[["term_code", "course", "crn"]].copy()
    return req, dec, enr, meetings, sections


def test_removes_only_granted_sections_across_all_requests_and_other_course_placements():
    retained, meetings, removed, coverage = reconstruct(*sample())
    assert set(retained.loc[retained.term_code.eq("1"), "course"]) == {"MATH 201", "EECE 610"}
    assert len(removed) == 3
    assert len(meetings) == 3  # duplicate meeting rows do not multiply
    assert coverage.loc[coverage.request_id.eq("r1"), "removed_rows"].item() == 3


def test_terms_are_isolated_and_originals_are_preserved():
    inputs = sample()
    original = inputs[2].copy(deep=True)
    retained, _, _, _ = reconstruct(*inputs)
    assert retained.loc[retained.term_code.eq("2"), "course"].tolist() == ["EECE 310"]
    pd.testing.assert_frame_equal(inputs[2], original)


def test_missing_or_partial_schedule_is_never_verified_or_complete():
    retained, meetings, _, coverage = reconstruct(*sample())
    for frame in (retained, meetings, coverage):
        assert not frame.request_time_verified.any()
        assert not frame.schedule_complete.any()
        assert frame.as_of.eq("").all()
    missing = coverage[coverage.request_id.eq("r4")].iloc[0]
    assert missing.status == "no_final_schedule_available"
    assert missing.retained_candidate_rows == 0


def test_all_removed_does_not_claim_a_verified_empty_schedule():
    req, dec, enr, meetings, sec = sample()
    dec = pd.concat([dec, pd.DataFrame([
        dict(term_code="1", student="S-a", placed_crn=crn, outcome="placed_requested")
        for crn in ["11", "50"]
    ])], ignore_index=True)
    retained, _, _, coverage = reconstruct(req, dec, enr, meetings, sec)
    assert not retained.term_code.eq("1").any()
    assert not coverage.request_time_verified.any()


def test_unknown_grant_is_flagged_and_rejection_does_not_delete_existing_section():
    req, dec, enr, meetings, sec = sample()
    dec = pd.concat([dec, pd.DataFrame([
        dict(term_code="1", student="S-a", placed_crn="", outcome="placed_section_unknown"),
        dict(term_code="1", student="S-a", placed_crn="50", outcome="rejected"),
    ])], ignore_index=True)
    retained, _, _, coverage = reconstruct(req, dec, enr, meetings, sec)
    assert "50" in set(retained.crn)
    assert coverage.loc[coverage.request_id.eq("r1"), "grants_without_known_crn"].item() == 1
