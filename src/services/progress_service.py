"""Read-only progress metrics powering the trainer dashboard.

All queries are pure-SQLite and never mutate state; the dashboard pages
in ``src/ui/`` read exclusively from the dataclasses exposed here.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from src.core.baseline import compute_level
from src.core.element import BaselineLevel, TrainingStatus
from src.db.queries import get_daily_logs_in_range, get_training, list_trainings
from src.db.sqlite import get_connection

logger = logging.getLogger("src.services.progress_service")

_STREAK_WINDOW_DAYS: int = 30
_P1_MIN_DAYS: int = 14
_RECALL_WINDOW_DAYS: int = 7


@dataclass
class TrainingProgress:
    """Real-time P0 snapshot for one training."""

    training_id: int
    topic: str
    status: TrainingStatus
    baseline_score: float
    baseline_level: BaselineLevel
    consecutive_days: int
    days_since_creation: int
    today_completion: float
    today_completed: int
    today_total: int
    last_active_at: datetime | None
    current_week: int
    # 知识点覆盖（2026-11-22 用户需求：热力图/仪表盘能看到知识点、题量、进度、覆盖）
    item_count: int = 0
    knowledge_points_total: int = 0
    knowledge_points_covered: int = 0
    knowledge_points: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class HomeDashboard:
    """Aggregated home-page snapshot."""

    trainings: list[TrainingProgress] = field(default_factory=list)
    total_active: int = 0
    total_all: int = 0
    avg_baseline: float | None = None


@dataclass
class P1Summary:
    """Secondary metrics, unlocked after two weeks of training."""

    has_enough_data: bool
    baseline_history_points: list[dict[str, Any]] = field(default_factory=list)
    recall_rates: list[dict[str, Any]] = field(default_factory=list)


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        logger.warning("Could not parse datetime: %r", text)
        return None
    # Defensive: legacy rows may have naive ISO strings — assume UTC.
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _to_date(value: Any) -> date | None:
    dt = _parse_dt(value)
    return dt.date() if dt is not None else None


def _coerce_status(value: str | None) -> TrainingStatus:
    if not value:
        return TrainingStatus.CREATED
    try:
        return TrainingStatus(value)
    except ValueError:
        logger.warning("Unknown training status %r, falling back to CREATED", value)
        return TrainingStatus.CREATED


def _coerce_level(value: str | None, score: float) -> BaselineLevel:
    if value:
        try:
            return BaselineLevel(value)
        except ValueError:
            logger.warning("Unknown baseline level %r, recomputing from score", value)
    return compute_level(score)


def _today_progress(training_id: int, today: date) -> tuple[int, int]:
    """Return ``(completed, total)`` for ``today``。

    事实源优先：Vue 全链路写 ``plan_items``（practiced_at / due_date），从不写
    daily_logs——旧实现只读 daily_logs，导致新模型训练的「今日/坚持」恒为 0
    （2026-11-23 用户报「明明去训练了，坚持什么的都是 0」）。daily_logs 仅作
    无计划项的旧数据（Streamlit 时代）回落。

    total = 今日已练 + 今日到期未练（提前练计入已完成，逾期未练计入待办）。
    """
    conn = get_connection()
    try:
        completed = conn.execute(
            "SELECT COUNT(*) AS n FROM plan_items "
            "WHERE training_id = ? AND kind = 'train' AND status = 'practiced' "
            "AND date(practiced_at, 'localtime') = ?",
            (int(training_id), today.isoformat()),
        ).fetchone()["n"]
        due_planned = conn.execute(
            "SELECT COUNT(*) AS n FROM plan_items "
            "WHERE training_id = ? AND kind = 'train' AND status = 'planned' "
            "AND due_date <= ?",
            (int(training_id), today.isoformat()),
        ).fetchone()["n"]
    finally:
        conn.close()
    if completed or due_planned:
        return int(completed), int(completed) + int(due_planned)
    logs = get_daily_logs_in_range(training_id, today, today)
    if logs:
        return int(logs[0].completed_count or 0), int(logs[0].total_tasks or 0)
    return 0, 0


def _consecutive_days(training_id: int, today: date) -> int:
    """Longest streak of completed days ending at or before ``today``."""
    window_start = today - timedelta(days=_STREAK_WINDOW_DAYS - 1)
    conn = get_connection()
    try:
        # 事实源优先：plan_items.practiced_at（提前练/只练不判都写）
        rows = conn.execute(
            """SELECT DISTINCT date(practiced_at, 'localtime') AS d
               FROM plan_items
               WHERE training_id = ? AND status = 'practiced'
                 AND practiced_at IS NOT NULL
                 AND date(practiced_at, 'localtime') BETWEEN ? AND ?""",
            (
                training_id,
                window_start.isoformat(),
                today.isoformat(),
            ),
        ).fetchall()
        # 旧数据回落：daily_logs 的完成日并集
        rows += conn.execute(
            """SELECT DISTINCT log_date AS d FROM daily_logs
               WHERE training_id = ?
                 AND log_date BETWEEN ? AND ?
                 AND completed_count > 0""",
            (
                training_id,
                window_start.isoformat(),
                today.isoformat(),
            ),
        ).fetchall()
    finally:
        conn.close()
    completed = sorted(
        {
            date.fromisoformat(str(row["d"]))
            for row in rows
            if row["d"] and str(row["d"]) <= today.isoformat()
        },
        reverse=True,
    )
    if not completed:
        return 0
    anchor = completed[0]
    streak = 0
    cursor = anchor
    for current in completed:
        if current == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        else:
            break
    return streak


def _empty_progress(training_id: int) -> TrainingProgress:
    return TrainingProgress(
        training_id=training_id,
        topic="",
        status=TrainingStatus.CREATED,
        baseline_score=0.0,
        baseline_level=BaselineLevel.LOW,
        consecutive_days=0,
        days_since_creation=0,
        today_completion=0.0,
        today_completed=0,
        today_total=0,
        last_active_at=None,
        current_week=1,
    )


def compute_training_progress(
    training_id: int,
    *,
    today: date | None = None,
) -> TrainingProgress:
    """Compute the P0 progress snapshot for one training."""
    ref_today = today or date.today()
    training = get_training(training_id)
    if training is None:
        logger.info("compute_training_progress: training %s not found", training_id)
        return _empty_progress(training_id)

    completed, total = _today_progress(training_id, ref_today)
    today_completion = completed / total if total > 0 else 0.0

    created_date = _to_date(training.created_at)
    days_since = max((ref_today - created_date).days, 0) if created_date else 0

    baseline_score = float(training.baseline_score or 0.0)

    item_count, knowledge_points = _knowledge_coverage(training_id)

    return TrainingProgress(
        training_id=int(training.id),
        topic=str(training.topic or ""),
        status=_coerce_status(training.status),
        baseline_score=baseline_score,
        baseline_level=_coerce_level(training.baseline_level, baseline_score),
        consecutive_days=_consecutive_days(training_id, ref_today),
        days_since_creation=days_since,
        today_completion=today_completion,
        today_completed=completed,
        today_total=total,
        item_count=item_count,
        knowledge_points_total=len(knowledge_points),
        knowledge_points_covered=sum(1 for kp in knowledge_points if kp["covered"]),
        knowledge_points=knowledge_points[:12],
        last_active_at=_parse_dt(training.last_active_at),
        current_week=int(training.current_week or 1),
    )


def _knowledge_coverage(training_id: int) -> tuple[int, list[dict[str, Any]]]:
    """当前路径的训练项聚合：题量（训练项数）+ 知识点覆盖（该知识点任一项 passed 即覆盖）。"""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT i.knowledge_point, i.title, i.status
               FROM training_items i
               JOIN path_stages s ON s.id = i.stage_id
               JOIN training_paths p ON p.id = s.path_id
               WHERE p.training_id = ?
               ORDER BY (p.status = 'confirmed') DESC, p.version DESC, s.ordinal, i.ordinal, i.id""",
            (int(training_id),),
        ).fetchall()
    finally:
        conn.close()
    item_count = len(rows)
    points: list[dict[str, Any]] = []
    seen: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = str(row["knowledge_point"] or row["title"] or "").strip()
        if not name:
            continue
        covered = str(row["status"]) == "passed"
        if name in seen:
            seen[name]["covered"] = seen[name]["covered"] or covered
        else:
            entry = {"name": name, "covered": covered}
            seen[name] = entry
            points.append(entry)
    return item_count, points


def compute_home_dashboard(
    *, today: date | None = None, visible_ids: set[int] | None = None
) -> HomeDashboard:
    """Aggregate the home-page snapshot across all trainings.

    ``visible_ids``：当前账号可见的训练集（member-invite/share-gate 之后的可见性口径）——
    指标（活跃/总数/平均基线）MUST 按可见集计算，否则跨用户数字泄漏
    （2026-11-23 用户报：q2ng 仪表盘显示全系统 10 个训练，自己的列表却是空的）。
    ``None`` = 个人版免登录，不限制。
    """
    ref_today = today or date.today()
    trainings = list_trainings()
    if visible_ids is not None:
        trainings = [t for t in trainings if int(t.id) in visible_ids]
    if not trainings:
        return HomeDashboard()

    progress_list: list[TrainingProgress] = []
    active_scores: list[float] = []
    for training in trainings:
        progress = compute_training_progress(int(training.id), today=ref_today)
        progress_list.append(progress)
        if progress.status == TrainingStatus.ACTIVE:
            active_scores.append(progress.baseline_score)

    return HomeDashboard(
        trainings=progress_list,
        total_active=sum(1 for p in progress_list if p.status == TrainingStatus.ACTIVE),
        total_all=len(progress_list),
        avg_baseline=(
            sum(active_scores) / len(active_scores) if active_scores else None
        ),
    )


def _baseline_history_points(training_id: int) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT recorded_at, baseline_score
               FROM baseline_history
               WHERE training_id = ?
               ORDER BY recorded_at""",
            (training_id,),
        ).fetchall()
    finally:
        conn.close()
    points: list[dict[str, Any]] = []
    for row in rows:
        recorded = _parse_dt(row["recorded_at"])
        if recorded is None:
            continue
        points.append(
            {
                "date": recorded.date().isoformat(),
                "score": float(row["baseline_score"]),
            }
        )
    return points


def _recent_recall_rates(training_id: int, today: date) -> list[dict[str, Any]]:
    window_start = today - timedelta(days=_RECALL_WINDOW_DAYS - 1)
    logs = get_daily_logs_in_range(training_id, window_start, today)
    rates: list[dict[str, Any]] = []
    for log in logs:
        if log.recall_success_rate is None:
            continue
        rates.append(
            {
                "date": str(log.log_date),
                "rate": float(log.recall_success_rate),
            }
        )
    return rates


def get_p1_summary(training_id: int) -> P1Summary:
    """Return P1 secondary metrics for a training.

    When ``has_enough_data`` is False, the point lists are empty and the
    caller should render a placeholder.
    """
    training = get_training(training_id)
    if training is None:
        return P1Summary(has_enough_data=False)

    created = _to_date(training.created_at)
    if not created:
        return P1Summary(has_enough_data=False)

    days_running = (date.today() - created).days
    if days_running < _P1_MIN_DAYS:
        return P1Summary(has_enough_data=False)

    return P1Summary(
        has_enough_data=True,
        baseline_history_points=_baseline_history_points(training_id),
        recall_rates=_recent_recall_rates(training_id, date.today()),
    )



def daily_activity(
    days: int = 91,
    *,
    training_ids: set[int] | list[int] | None = None,
    conn: Any | None = None,
) -> list[dict[str, Any]]:
    """每日作答热力（GitHub 贡献图风格的数据源）：``[{date, count, trainings, knowledge_points}]``。

    口径：``practice_attempts`` 按**服务器本地日期**分组（一题一次判分计 1）：
    ``count``=当日作答条数，``trainings``=当日有作答的去重训练数，
    ``knowledge_points``=当日覆盖的去重知识点数（经 question_bank 按
    (training_id, item_key) join；无题库回指的尝试不计入知识点）；返回覆盖近
    ``days`` 天的连续区间（零天补 0），按日期升序。
    ``training_ids``：按可见训练集过滤（修跨用户热力泄漏）；None=不过滤。
    纯 SQL，只读。
    """
    from src.db.sqlite import get_connection as _connect

    active = conn or _connect()
    own = conn is None
    base_sql = (
        "SELECT date(pa.created_at, 'localtime') AS d, COUNT(*) AS n, "
        "COUNT(DISTINCT pa.training_id) AS t, "
        "COUNT(DISTINCT qb.knowledge_point) AS kp "
        "FROM practice_attempts pa "
        "LEFT JOIN question_bank qb ON qb.training_id = pa.training_id AND qb.item_key = pa.item_key "
        "{where}GROUP BY d"
    )
    try:
        if training_ids is not None:
            # 空集也是有效过滤（= 看不到任何训练 → 热力全 0），不能用 truthy 判断
            ids = [int(t) for t in training_ids]
            placeholders = ", ".join("?" for _ in ids)
            rows = active.execute(
                base_sql.format(where=f"WHERE pa.training_id IN ({placeholders}) "), ids
            ).fetchall()
        else:
            rows = active.execute(base_sql.format(where="")).fetchall()
    finally:
        if own:
            active.close()
    by_day = {
        str(r[0]): {"count": int(r[1] or 0), "trainings": int(r[2] or 0), "knowledge_points": int(r[3] or 0)}
        for r in rows
    }
    today = date.today()
    start = today - timedelta(days=days - 1)
    out: list[dict[str, Any]] = []
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        stats = by_day.get(d, {"count": 0, "trainings": 0, "knowledge_points": 0})
        out.append({"date": d, **stats})
    return out


__all__ = [
    "daily_activity",
    "TrainingProgress",
    "HomeDashboard",
    "P1Summary",
    "compute_training_progress",
    "compute_home_dashboard",
    "get_p1_summary",
]