from pathlib import Path

import run_input_comparison


def test_comparison_driver_targets_real_scripts_after_relocation(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(run_input_comparison, 'invoke', lambda name, *args: calls.append((name, args)))
    monkeypatch.setattr('sys.argv', ['run_input_comparison.py', '--output', str(tmp_path/'new-run')])
    run_input_comparison.main()
    system = Path(run_input_comparison.__file__).resolve().parents[2]/'last-and-final-system'
    assert len(calls) == 5
    for name, _ in calls:
        assert (system/name).is_file()
    assert Path(calls[-1][0]).parent == Path(run_input_comparison.__file__).resolve().parent
    assert calls[-1][1][-1] == tmp_path/'new-run/report'
