"""Follow-up of recommendations: owner, due date, status, and every change with its author.

Nothing is sent to anybody: no message, no reminder. The list is consulted here, or exported.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlalchemy import select

from polisight.store.db import Database, Recommendation, RecommendationEvent

STATUSES = ("proposed", "accepted", "in_progress", "done", "dropped")
CLOSED = {"done", "dropped"}


class FollowUpError(ValueError):
    """A change cannot be recorded."""


def _iso(day: str) -> str:
    try:
        return date.fromisoformat(day).isoformat() if day else ""
    except ValueError as exc:
        raise FollowUpError("a due date is written YYYY-MM-DD") from exc


def open_recommendation(db: Database, *, study_id: int, run_pk: int, title: str, text: str, language: str,
                        rests_on: list[str], by: str, role: str, draft_id: str = "") -> int:
    """Start following a recommendation. The same accepted draft is followed once."""
    with db.session() as session:
        if draft_id and session.scalar(select(Recommendation).where(
                Recommendation.run_pk == run_pk, Recommendation.draft_id == draft_id)):
            raise FollowUpError("this recommendation is already followed up")
        item = Recommendation(study_id=study_id, run_pk=run_pk, draft_id=draft_id, title=title.strip(),
                              text=text.strip(), language=language, rests_on=json.dumps(rests_on),
                              created_by=by)
        session.add(item)
        session.flush()
        session.add(RecommendationEvent(recommendation_id=item.id, actor=by, role=role, status="proposed"))
        return item.id


def change(db: Database, recommendation_id: int, *, by: str, role: str, status: str | None = None,
           owner: str | None = None, due: str | None = None, note: str = "") -> dict[str, Any]:
    """Add a line to the history. What is not given stays as it was; dropping one says why."""
    with db.session() as session:
        if session.get(Recommendation, recommendation_id) is None:
            raise FollowUpError("no such recommendation")
        last = session.scalars(select(RecommendationEvent).where(
            RecommendationEvent.recommendation_id == recommendation_id).order_by(
            RecommendationEvent.id.desc())).first()
        assert last is not None
        new = {"status": last.status if status is None else status,
               "owner": last.owner if owner is None else owner.strip(),
               "due": last.due if due is None else _iso(due.strip())}
        if new["status"] not in STATUSES:
            raise FollowUpError(f"the status is one of {', '.join(STATUSES)}")
        if len(new["owner"]) > 200 or len(note) > 2000:
            raise FollowUpError("owner or note too long")
        same = new == {"status": last.status, "owner": last.owner, "due": last.due}
        if same and not note.strip():
            raise FollowUpError("nothing changes: give a status, an owner, a due date or a note")
        if new["status"] == "dropped" and last.status != "dropped" and not note.strip():
            raise FollowUpError("say why the recommendation is dropped")
        session.add(RecommendationEvent(recommendation_id=recommendation_id, actor=by, role=role,
                                        note=note.strip(), **new))
    return new


def listed(db: Database, *, today: date | None = None) -> list[dict[str, Any]]:
    """Every recommendation with its present state and its history: open ones first, by due date."""
    now = (today or date.today()).isoformat()
    with db.session() as session:
        items = list(session.scalars(select(Recommendation).order_by(Recommendation.id)))
        events = list(session.scalars(select(RecommendationEvent).order_by(RecommendationEvent.id)))
    out = []
    for item in items:
        history = [{"at": e.at.isoformat(timespec="seconds"), "by": e.actor, "role": e.role,
                    "status": e.status, "owner": e.owner, "due": e.due, "note": e.note}
                   for e in events if e.recommendation_id == item.id]
        last = history[-1]
        out.append({
            "id": item.id, "study_id": item.study_id, "run": item.run_pk, "draft": item.draft_id,
            "title": item.title, "text": item.text, "language": item.language,
            "rests_on": json.loads(item.rests_on), "created_by": item.created_by,
            "created_at": item.created_at.isoformat(timespec="seconds"),
            "status": last["status"], "owner": last["owner"], "due": last["due"],
            "overdue": bool(last["due"]) and last["due"] < now and last["status"] not in CLOSED,
            "history": history})
    return sorted(out, key=lambda r: (r["status"] in CLOSED, r["due"] or "9999", r["id"]))
