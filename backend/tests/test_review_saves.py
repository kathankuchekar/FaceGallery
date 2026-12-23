import sqlite3

import pytest
from app import review_saves, recognition
from test_catalogue import cat, reopened
from test_recognition import pending, call, undo
from test_management import pair, call as people


def submit(cat, ids, token="one", decision="same"):
    return call(cat, "submit", ids=ids, token=token, target=1, decision=decision, skipped=False)


def settled(cat):
    cat.review_saves.worker.submit(lambda: None).result(timeout=5)
    return call(cat, "save_status")


def test_people_queue_restart_and_undo(cat, tmp_path, monkeypatch):
    a, b = pair(cat, tmp_path)
    original = people(cat)
    monkeypatch.setattr(cat.review_saves, "drain", lambda: None)
    merge = dict(op="merge", people=[a, b], target=a, name="Merged")
    call(cat, "submit", token="merge", edit=merge)
    call(cat, "submit", token="merge", edit=merge)
    call(cat, "submit", token="retired", edit=dict(op="rename", target=b, name="Stale"))
    rename = dict(op="rename", target=a, name="New name")
    call(cat, "submit", token="name", edit=rename)
    assert len(call(cat, "save_status")["pending"]) == 3
    assert people(cat) == original
    cat.close()
    with reopened(cat) as again:
        state = settled(again)
        assert [j["token"] for j in state["failed"]] == ["retired"]
        assert [h["label"] for h in state["history"]] == ["Rename person", "Merge people"]
        group, = people(again)["groups"]
        assert (group["id"], group["count"], group["name"]) == (a, 3, "New name")
        undo(again)
        assert people(again)["groups"][0]["name"] == "Merged"
        undo(again)
        assert people(again) == original
        call(again, "submit", token="retired", edit=state["failed"][0]["edit"])
        assert not settled(again)["failed"]
        assert next(g for g in people(again)["groups"] if g["id"] == b)["name"] == "Stale"


def test_review_and_rename_keep_order(cat, tmp_path, monkeypatch):
    ids = pending(cat, tmp_path)
    with monkeypatch.context() as pause:
        pause.setattr(cat.review_saves, "drain", lambda: None)
        submit(cat, ids[:1])
        call(cat, "submit", token="edit", edit=dict(op="rename", target=1, name="Updated"))
        submit(cat, ids[1:], "last", "different")
    call(cat, "resume_saves")
    state = settled(cat)
    assert not state["failed"]
    assert [row["label"] for row in state["history"]] == [
        "Reject 1 suggestions", "Rename person", "Confirm 1 suggestions"]


def test_invalid_people_jobs(cat):
    with pytest.raises(ValueError, match="surviving"):
        call(cat, "submit", token="a", edit=dict(op="merge", people=[1, 2], target=3))
    with pytest.raises(ValueError, match="one edit"):
        call(cat, "submit", token="b", ids=[2], edit=dict(op="rename", target=1))
    assert not settled(cat)["pending"]


def test_order_idempotence_and_undo(cat, tmp_path):
    ids = pending(cat, tmp_path)
    submit(cat, ids[:1])
    submit(cat, ids[1:], "two", "different")
    assert submit(cat, ids[:1])["accepted"]
    state = settled(cat)
    assert not state["pending"] and not state["failed"]
    assert [row["label"] for row in state["history"][:2]] == [
        "Reject 1 suggestions", "Confirm 1 suggestions"]
    assert call(cat, "queue")["total"] == 0
    undo(cat)
    submit(cat, ids[1:], "two", "different")
    settled(cat)
    assert call(cat, "queue")["total"] == 1


def test_recover_accepted_on_restart(cat, tmp_path, monkeypatch):
    ids = pending(cat, tmp_path)
    monkeypatch.setattr(cat.review_saves, "drain", lambda: None)
    submit(cat, ids)
    submit(cat, ids)
    assert len(call(cat, "save_status")["pending"]) == 1
    with pytest.raises(ValueError, match="already saving"):
        submit(cat, ids, "other")
    cat.close()
    with reopened(cat) as again:
        state = settled(again)
        assert not state["pending"] and not state["failed"]
        assert call(again, "queue")["total"] == 0
        assert len(state["history"]) == 1


def test_stale_batch_rolls_back_and_next_save_runs(cat, tmp_path):
    ids = pending(cat, tmp_path)
    submit(cat, [ids[0], 99999])
    submit(cat, ids[1:], "two")
    state = settled(cat)
    assert len(state["history"]) == 1
    assert state["failed"][0]["token"] == "one"
    assert call(cat, "queue")["total"] == 1
    call(cat, "dismiss_save", token="one")
    assert not call(cat, "save_status")["failed"]


def test_receipt_failure_does_not_half_apply(cat, tmp_path, monkeypatch):
    ids = pending(cat, tmp_path)
    original = review_saves.write
    def fail(db, state):
        if state["done"]:
            raise sqlite3.OperationalError("disk full")
        original(db, state)
    with monkeypatch.context() as patch:
        patch.setattr(review_saves, "write", fail)
        submit(cat, ids)
        state = settled(cat)
        assert state["blocked"] and state["pending"] and not state["history"]
        assert call(cat, "queue")["total"] == 2
    call(cat, "resume_saves")
    state = settled(cat)
    assert not state["blocked"] and len(state["history"]) == 1
    assert call(cat, "queue")["total"] == 0


def test_skip_and_failed_retry(cat, tmp_path, monkeypatch):
    ids = pending(cat, tmp_path)
    with monkeypatch.context() as patch:
        def fail(*args):
            raise ValueError("Retry later")
        patch.setattr(recognition, "bulk", fail)
        submit(cat, ids, decision="skip")
        assert settled(cat)["failed"]
    submit(cat, ids, decision="skip")
    assert not settled(cat)["failed"]
    assert call(cat, "queue")["cards"][0]["skipped"]
    submit(cat, ids, "different-click")
    assert settled(cat)["failed"]
    assert call(cat, "queue")["total"] == 2
