"""An applied scoped edit stays applied: its record cannot be changed afterwards."""

from pathlib import Path

import pytest

from leafgit.scoped_edit import ScopedEditStore


def test_applied_edit_cannot_be_rejected_or_applied_again(tmp_path: Path) -> None:
    tex = tmp_path / "main.tex"
    tex.write_text("one\ntwo\n", encoding="utf-8")
    mgr = ScopedEditStore(tmp_path)
    task = mgr.create_task("p", "main.tex", 1, 1, "rewrite")
    mgr.submit_proposal(task.edit_id, "uno")
    mgr.accept_task(task.edit_id)

    for action in (mgr.accept_task, mgr.reject_task):
        with pytest.raises(ValueError, match="already accepted"):
            action(task.edit_id)
    with pytest.raises(ValueError, match="already accepted"):
        mgr.submit_proposal(task.edit_id, "eins")
    assert tex.read_text(encoding="utf-8") == "uno\ntwo\n"
    after = mgr.get_task(task.edit_id)
    assert after is not None and after.status == "accepted"
