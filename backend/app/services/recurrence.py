from datetime import date
from typing import List, Set

from sqlalchemy.exc import IntegrityError

from sqlmodel import Session, delete, select

from app.services import categories as categories_service
from app.models.enums import RecurrencePattern, TaskStatus
from app.models.task import RecurrenceRule, RecurrenceSkip, Task
from app.schemas import RecurringTaskCreate


def create_recurring_task(session: Session, data: RecurringTaskCreate) -> RecurrenceRule:
    rule = RecurrenceRule(
        title=data.title,
        description=data.description,
        category=categories_service.ensure(session, data.category).key,
        priority=data.priority,
        estimated_duration=data.estimated_duration,
        tags=data.tags,
        pattern=data.pattern,
        days_of_week=data.days_of_week,
        interval_days=data.interval_days,
        day_of_month=data.day_of_month,
        start_date=data.start_date,
        end_date=data.end_date,
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return rule


def occurs_on(rule: RecurrenceRule, d: date) -> bool:
    if d < rule.start_date:
        return False
    if rule.end_date is not None and d > rule.end_date:
        return False

    if rule.pattern == RecurrencePattern.daily:
        return True
    if rule.pattern == RecurrencePattern.weekdays:
        return d.weekday() < 5
    if rule.pattern == RecurrencePattern.weekly:
        return (d - rule.start_date).days % 7 == 0
    if rule.pattern == RecurrencePattern.specific_days:
        return d.weekday() in (rule.days_of_week or [])
    if rule.pattern == RecurrencePattern.monthly:
        target_day = rule.day_of_month or rule.start_date.day
        return d.day == target_day
    if rule.pattern == RecurrencePattern.custom_interval:
        interval = rule.interval_days or 1
        return (d - rule.start_date).days % interval == 0
    return False


def _materialized_rule_ids(session: Session, d: date) -> Set[str]:
    return set(session.exec(
        select(Task.recurrence_rule_id).where(Task.occurrence_date == d, Task.recurrence_rule_id.is_not(None))
    ).all())


def _skipped_rule_ids(session: Session, d: date) -> Set[str]:
    return set(session.exec(select(RecurrenceSkip.rule_id).where(RecurrenceSkip.skip_date == d)).all())


def _materialize(session: Session, d: date) -> List[Task]:
    rules = session.exec(select(RecurrenceRule).where(RecurrenceRule.active == True)).all()  # noqa: E712
    done = _materialized_rule_ids(session, d)
    skipped = _skipped_rule_ids(session, d)
    created: List[Task] = []
    for rule in rules:
        if rule.id in done or rule.id in skipped or not occurs_on(rule, d):
            continue
        task = Task(
            title=rule.title,
            description=rule.description,
            status=TaskStatus.todo,
            priority=rule.priority,
            category=rule.category,
            tags=list(rule.tags or []),
            due_date=d,
            estimated_duration=rule.estimated_duration,
            source="recurring",
            recurrence_rule_id=rule.id,
            occurrence_date=d,
        )
        session.add(task)
        created.append(task)

    if not created:
        return created
    session.commit()

    # Another request may have made this occurrence and deleted it between
    # our reads and our commit; then nothing conflicted and we've just
    # recreated it. A deletion removes the task and records its skip in one
    # transaction, so it either committed before our insert (and its skip
    # is visible now) or after (and it deleted a row we couldn't have
    # inserted). Re-reading skips after committing therefore catches it on
    # every backend, without locks.
    resurrected = _skipped_rule_ids(session, d) & {t.recurrence_rule_id for t in created}
    if resurrected:
        session.exec(delete(Task).where(
            Task.occurrence_date == d, Task.recurrence_rule_id.in_(resurrected)
        ))
        session.commit()
    kept = [t for t in created if t.recurrence_rule_id not in resurrected]
    for task in kept:
        session.refresh(task)
    return kept


def ensure_occurrences_for_date(session: Session, d: date) -> List[Task]:
    """
    Idempotently materialize a Task row for every active recurrence rule
    that fires on date `d`. Safe to call repeatedly (e.g. on every
    `get_today` request) — existing occurrences are never duplicated or
    modified, which keeps completion history intact.

    Several requests do this at once (Today's widgets load together), so
    the database enforces one row per (rule, day) (uq_tasks_rule_occurrence)
    and a request that loses the race rolls back and looks again: the
    other request's rows stand.
    """
    for _ in range(3):
        try:
            return _materialize(session, d)
        except IntegrityError:
            session.rollback()
    return []


def delete_task(session: Session, task: Task) -> None:
    """Delete a task. For a recurring occurrence, also record its day as
    skipped (in the same transaction) so ensure_occurrences_for_date doesn't
    materialize it again."""
    rule_id, day = task.recurrence_rule_id, task.occurrence_date
    if rule_id and day and session.get(RecurrenceSkip, (rule_id, day)) is None:
        session.add(RecurrenceSkip(rule_id=rule_id, skip_date=day))
    session.delete(task)
    session.commit()
