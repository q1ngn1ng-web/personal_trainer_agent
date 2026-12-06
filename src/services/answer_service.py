"""训练作答：**系统出题 → 用户作答 → 系统判分**。

这一层修掉一个逻辑错误：以前训练项只有"知识点名"，判对判错靠用户自己点按钮——
既没有题目，也把客观表现交给了主观。现在按用户要求改成：

* 每道训练题**由系统出题**（基于资料片段与轮次难度，落库到 `plan_items.question`）；
* 用户在任务卡上**作答**，系统**判分**（口径与测验一致，只出 pass / fail）；
* 判分结果写进 `practice_attempts`（客观表现的唯一来源），连续 2 次通过 → 达标。

例外（后置能力）：题在**第三方题库**（如 LeetCode）且对方没有 API 时，系统只能安排任务、
用户自己核对结果——这条**本轮不做**，需要时再单独开放"外部题目自评"入口。
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from src.core.plan import local_today
from src.db.sqlite import get_connection
from src.llm.client import PROMPT_REGISTRY, complete, default_model
from src.llm.schema import SCHEMA_REGISTRY
from src.services import attempt_service, grading_cache, memory_service, plan_service
from src.services.grading_service import (
    correct_key_of,
    fill_blanks_of,
    fill_key_from_reference,
    grade_objective,
    parse_options,
)

logger = logging.getLogger("src.services.answer_service")

#: 出题时喂给模型的资料片段长度
_SAMPLE_CHARS: int = 600

#: 5 轮的轮次总数（题目难度随轮次递进）
_TOTAL_ROUNDS: int = 5

#: 连败计数的判分来源（coach-memory）：llm/quiz/rule 都是系统判分（有客观信号）；
#: self=自评（无客观信号）不计，practice-only 不落 attempts 天然不计。
GRADED_STREAK_SOURCES: tuple[str, ...] = ("llm", "quiz", "rule")

#: 连败提示触发阈值（用户原案：前三次不理想、第四次再错即提示）
COACH_HINT_STREAK_THRESHOLD: int = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(conn: sqlite3.Connection | None = None) -> sqlite3.Connection:
    return conn if conn is not None else get_connection()


def _task_context(active: sqlite3.Connection, plan_id: int) -> dict[str, Any] | None:
    """取一条计划项 + 它对应的训练项/训练信息（含题型与选项，供客观题分流）。"""
    row = active.execute(
        """
        SELECT p.id AS plan_id, p.training_id, p.item_key, p.round_index, p.kind,
               p.question, p.reference_answer, p.points, p.answer_text, p.verdict, p.status,
               p.question_type, p.options,
               t.topic AS training_topic,
               i.title, i.knowledge_point, i.item_type, i.difficulty_tier, i.source_chunk_ids
        FROM plan_items p
        JOIN trainings t ON t.id = p.training_id
        LEFT JOIN training_items i ON i.item_key = p.item_key AND i.stage_id IN (
            SELECT s.id FROM path_stages s WHERE s.path_id = (
                SELECT tp.id FROM training_paths tp WHERE tp.training_id = p.training_id
                ORDER BY (tp.status = 'confirmed') DESC, tp.version DESC LIMIT 1
            )
        )
        WHERE p.id = ?
        """,
        (int(plan_id),),
    ).fetchone()
    return dict(row) if row else None


def _sample_text(active: sqlite3.Connection, source_chunk_ids: Any) -> str:
    """取训练项回指的资料片段（出题依据）。"""
    ids = source_chunk_ids
    if isinstance(ids, str):
        try:
            ids = json.loads(ids)
        except json.JSONDecodeError:
            ids = []
    if not isinstance(ids, list) or not ids:
        return ""
    placeholders = ", ".join("?" for _ in ids)
    try:
        rows = active.execute(
            f"SELECT text FROM source_chunks WHERE id IN ({placeholders}) ORDER BY ordinal LIMIT 2",
            [int(value) for value in ids],
        ).fetchall()
    except (TypeError, ValueError, sqlite3.Error):
        return ""
    return "\n\n".join(str(row["text"]) for row in rows)[:_SAMPLE_CHARS]


def _probe_question(
    active: sqlite3.Connection, training_id: int, knowledge_point: str
) -> tuple[str, str]:
    """理解边缘探测阶段留下的现成题目（八股资料里常常就是问答对）。"""
    if not knowledge_point:
        return "", ""
    row = active.execute(
        "SELECT question, reference_answer FROM edge_assessments "
        "WHERE training_id = ? AND knowledge_point = ? ORDER BY id DESC LIMIT 1",
        (int(training_id), knowledge_point),
    ).fetchone()
    if row is None:
        return "", ""
    return str(row["question"] or ""), str(row["reference_answer"] or "")


def _normalize_points(raw: Any) -> list[dict[str, Any]] | None:
    """把模型输出的要点清单整理成可落库的规范形态。

    宽进严出：缺 point_id / 重复 id / 权重非法的条目逐条修正或丢弃；
    最终少于 1 条有效要点时返回 ``None``（判分自动退回整体二元判定）。
    """
    if not isinstance(raw, list):
        return None
    points: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        try:
            weight = float(item.get("weight"))
            if weight <= 0:
                weight = 1.0
        except (TypeError, ValueError):
            weight = 1.0
        points.append(
            {
                "point_id": str(item.get("point_id") or "").strip(),
                "text": text,
                "weight": weight,
                "is_required": bool(item.get("is_required")),
            }
        )
    if not points:
        return None
    # 补齐 / 去重 point_id：以 p1、p2… 重排，保证键唯一且稳定
    seen: set[str] = set()
    for index, point in enumerate(points, start=1):
        pid = point["point_id"]
        if not pid or pid in seen:
            pid = f"p{index}"
            counter = index
            while pid in seen:
                counter += 1
                pid = f"p{counter}"
            point["point_id"] = pid
        seen.add(pid)
    return points


def _parse_points_json(raw: Any) -> list[dict[str, Any]]:
    """读取 plan_items.points 列（JSON），坏数据一律当没有要点处理。"""
    if isinstance(raw, list):
        normalized = _normalize_points(raw)
        return normalized or []
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    normalized = _normalize_points(data)
    return normalized or []


def ensure_question(
    plan_id: int, *, conn: sqlite3.Connection | None = None
) -> dict[str, Any]:
    """确保这条计划项有题目与参考答案（幂等，已生成就不再调用模型）。

    出题优先级：模型出题 → 探测阶段的现成题 → 通用问法（保证界面上永远有题可答）。
    """
    active = _connect(conn)
    own = conn is None
    try:
        context = _task_context(active, plan_id)
        if context is None:
            raise ValueError(f"plan item not found: {plan_id}")
        if context.get("question"):
            return {
                "question": str(context["question"]),
                "reference_answer": str(context.get("reference_answer") or ""),
                "source": "stored",
                "points": _parse_points_json(context.get("points")),
                "question_type": context.get("question_type"),
                "options": context.get("options"),
            }

        knowledge_point = str(context.get("knowledge_point") or context.get("title") or "")
        sample = _sample_text(active, context.get("source_chunk_ids"))
        question, answer, source = "", "", "fallback"
        points_json: str | None = None

        variables = {
            "topic": str(context.get("training_topic") or ""),
            "knowledge_point": knowledge_point,
            "round_index": int(context.get("round_index") or 1),
            "total_rounds": _TOTAL_ROUNDS,
            "sample_text": sample or "（这道题没有关联资料片段，请按知识点本身出题）",
        }
        # 降级路径（probe/fallback）的题目按 qa 语义判分；question_type/options 仅在
        # LLM 成功产出时由下方分支填写（客观题分流：题型与选项随题固化）。
        question_type = "qa"
        options_json = None
        try:
            result = complete(
                "train_question",
                variables,
                schema=SCHEMA_REGISTRY["train_question"],
                training_id=int(context["training_id"]),
            )
            output = result.get("output_json") or {}
            question = str(output.get("question") or "").strip()
            answer = str(output.get("reference_answer") or "").strip()
            question_type = str(output.get("question_type") or "qa")
            options_json = None
            if question:
                source = "llm"
                # 出题时固化要点清单：判分只引用不再生成（与测验同约束）
                normalized = _normalize_points(output.get("points"))
                if normalized:
                    points_json = json.dumps(normalized, ensure_ascii=False)
                # 客观题分流：题型与选项随题固化到 plan_items（判分零 LLM 的数据基础）。
                # 选项缺失/非法的选择题降级为 qa 语义判分——不伪造客观判定。
                if question_type == "choice":
                    normalized_options = parse_options(output.get("options"))
                    if normalized_options and correct_key_of(json.dumps(normalized_options, ensure_ascii=False)):
                        options_json = json.dumps(normalized_options, ensure_ascii=False)
                    else:
                        question_type = "qa"
                elif question_type == "fill":
                    # 填空题校验（2026-11-23 修复）：题干必须用 ___ 标空，且具备
                    # 每空答案键——options（key=空序号、text=标准答案，多写法用 ;
                    # 分隔）或旧约定的 pipe 拼接参考答案（"RDB|AOF"）——空数与键数
                    # 一致才固化；否则降级 qa——此前 fill 从不校验也不存键，题干
                    # 没有空位的"伪填空"照存、判分时无键可比对必 0 分。
                    normalized_options = parse_options(output.get("options"))
                    blanks = fill_blanks_of(
                        json.dumps(normalized_options, ensure_ascii=False)
                        if normalized_options
                        else None
                    )
                    marker_count = len(re.findall(r"_{3,}", question))
                    pipe_key = fill_key_from_reference(answer)
                    keyed = (blanks and marker_count == len(blanks)) or (
                        pipe_key and marker_count == len(pipe_key)
                    )
                    if keyed:
                        if blanks:
                            options_json = json.dumps(normalized_options, ensure_ascii=False)
                    else:
                        question_type = "qa"
        except Exception as exc:  # 模型不可用不该让用户没题可做（失败审计由客户端写入）
            logger.warning("ensure_question: LLM unavailable (%s), using fallback", exc)

        if not question:
            question, answer = _probe_question(
                active, int(context["training_id"]), knowledge_point
            )
            source = "probe" if question else "fallback"
        if not question:
            round_index = int(context.get("round_index") or 1)
            hint = "凭理解说出" if round_index <= 2 else "不看资料讲清"
            question = f"请{hint}「{knowledge_point}」的关键要点与适用场景。"
            answer = sample[:200] or "（资料里没有可用片段，先按你的理解回答）"

        active.execute(
            "UPDATE plan_items SET question = ?, reference_answer = ?, points = ?, "
            "question_type = ?, options = ? WHERE id = ?",
            (question, answer or None, points_json, question_type, options_json, int(plan_id)),
        )
        if own:
            active.commit()
        return {
            "question": question,
            "reference_answer": answer,
            "source": source,
            "question_type": question_type,
            "options": options_json,
            "points": json.loads(points_json) if points_json else [],
        }
    finally:
        if own:
            active.close()


def _grade_answer(context: dict[str, Any], answer: str) -> dict[str, Any]:
    """用与测验相同的口径判分：有要点清单走「逐条判定 → 规则算分」，否则退回整体二元判定。

    返回 ``{"graded", "verdict", "reason", "score", "point_results"}``；
    ``score`` / ``point_results`` 仅在要点判分路径下有值（客观表现可解释的来源）。
    """
    from src.services.grading_service import (
    build_point_results,
        MISSING,
        POINT_VERDICTS,
        PointSpec,
        grade_question,
    )

    specs = [
        PointSpec(
            point_id=str(point["point_id"]),
            text=str(point["text"]),
            weight=float(point["weight"]),
            required=bool(point["is_required"]),
        )
        for point in _parse_points_json(context.get("points"))
    ]
    payload = [
        {
            "item_key": str(context.get("item_key") or ""),
            "question": str(context.get("question") or ""),
            "reference_answer": str(context.get("reference_answer") or ""),
            "answer": answer,
            "points": [
                {
                    "point_id": spec.point_id,
                    "text": spec.text,
                    "weight": spec.weight,
                    "is_required": spec.required,
                }
                for spec in specs
            ],
        }
    ]
    outcome = {
        "graded": False,
        "verdict": "",
        "reason": "",
        "score": None,
        "point_results": None,
        "graded_by": None,
    }
    # 客观题分流（2026-11-15 修复）：choice/fill 走确定性判分，零模型调用。
    # 此前主链无分流，选择题也被送进 LLM 语义判分（ADR-0022 硬约束未接通）。
    objective = grade_objective(
        str(context.get("question_type") or "qa"),
        answer,
        expected=context.get("reference_answer"),
        correct_key=correct_key_of(context.get("options")),
        options=parse_options(context.get("options")),
    )
    if objective is not None:
        outcome.update(
            graded=True,
            verdict="pass" if objective.passed else "fail",
            reason=objective.reason,
            score=round(float(objective.score), 4),
            point_results=None,
            graded_by="rule",
        )
        return outcome
    variables = {
        "items": json.dumps(payload, ensure_ascii=False, indent=2),
        "memory_block": memory_service.grade_memory_block(
            context.get("training_id"), context.get("item_key")
        ),
    }
    # 判分一致性（change grading-consistency）：同（模型, prompt 版本, 题, 参考答案,
    # 要点清单, 作答）直接复用缓存的模型判定——重判可复现、不重复付费；
    # 记忆背景不进键（口径约定它不改判定）。
    prompt_version = PROMPT_REGISTRY["quiz_grade"][1]
    key = grading_cache.cache_key(
        # 运行时解析模型名（per-user-model-config）：按训练属主的三层配置——
        # 未覆盖时与 env 常量同值、键不变；属主换配置后键自动变化 → 缓存失效重判
        default_model(context.get("training_id")),
        prompt_version,
        context.get("question"),
        context.get("reference_answer"),
        json.dumps(payload[0]["points"], ensure_ascii=False),
        answer,
    )
    cached = grading_cache.lookup(key)
    if cached is not None:
        output = cached
    else:
        try:
            result = complete(
                "quiz_grade",
                variables,
                schema=SCHEMA_REGISTRY["quiz_grade"],
                training_id=context.get("training_id"),
                call_purpose="daily_grade",
            )
        except Exception as exc:
            # 失败审计由客户端写入 llm_calls；判分不可用时 graded=False，不伪造对错
            logger.warning("grade_answer: LLM unavailable (%s)", exc)
            return outcome
        output = result.get("output_json") or {}
        if output:
            grading_cache.store(
                key,
                prompt_version,
                default_model(context.get("training_id")),
                output,
                tokens_in=result.get("tokens_in", 0),
                tokens_out=result.get("tokens_out", 0),
                latency_ms=result.get("latency_ms", 0),
            )
    results = output.get("results") or []
    if not results:
        return outcome
    entry = results[0]
    reason = str(entry.get("reason") or "")

    # 要点判分路径：模型逐条判定，规则层算分与达标（模型不得直接决定 pass/fail）
    verdicts: dict[str, str] = {}
    evidences: dict[str, str] = {}
    for point in entry.get("point_verdicts") or []:
        if not isinstance(point, dict):
            continue
        pid = str(point.get("point_id") or "")
        verdict = str(point.get("verdict") or "")
        if pid and verdict in POINT_VERDICTS:
            verdicts[pid] = verdict
            evidences[pid] = str(point.get("evidence") or "")
    if specs and verdicts:
        graded = grade_question(
            "qa",
            answer=answer,
            points=specs,
            point_verdicts=verdicts,
        )
        # dict 格式 + 证据快照（grading-rubric-hardening）：同时修复此前 list 格式
        # 导致 derive_mistake_reasons 不认、错因不落库的断链
        point_results = build_point_results(
            graded,
            text_by_pid={spec.point_id: spec.text for spec in specs},
            evidence_by_pid=evidences,
            answer_text=answer,
        )
        outcome.update(
            graded=True,
            verdict="pass" if graded.passed else "fail",
            reason=graded.reason or reason,
            score=round(float(graded.score), 4),
            point_results=point_results,
            graded_by="llm",
        )
        return outcome

    # 无要点（或模型未按要点返回）：退回整体二元判定
    outcome.update(
        graded=True,
        verdict="pass" if entry.get("verdict") == "pass" else "fail",
        reason=reason,
        graded_by="llm",
    )
    return outcome


class PointsLockedError(Exception):
    """该计划项已有判分作答（graded attempt），要点已锁定——首判前才可编辑。"""


def update_points(
    plan_id: int,
    points: list[dict[str, Any]],
    *,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """编辑该计划项的要点清单（grading-rubric-hardening：首判前可修 rubric）。

    规则：必须有题目（先出题）；存在 source='llm' 的判分作答即锁定；
    重新编号 p1..pN；weight 限 0.5-5；返回归一化后的清单。
    编辑只影响后续判分，MUST NOT 触碰历史作答。
    """
    active = _connect(conn)
    own = conn is None
    try:
        row = active.execute(
            "SELECT question FROM plan_items WHERE id = ?", (int(plan_id),)
        ).fetchone()
        if row is None:
            raise ValueError("计划项不存在")
        if not str(row["question"] or "").strip():
            raise ValueError("该任务还没有题目，先出题再编辑要点")
        locked = active.execute(
            "SELECT 1 FROM practice_attempts WHERE plan_id = ? AND source = 'llm' LIMIT 1",
            (int(plan_id),),
        ).fetchone()
        if locked:
            raise PointsLockedError("该题已判分，要点已锁定不可编辑")
        if not points:
            raise ValueError("至少保留一条要点")

        normalized: list[dict[str, Any]] = []
        for idx, entry in enumerate(points, start=1):
            text = str(entry.get("text") or "").strip()
            if not text:
                raise ValueError(f"第 {idx} 条要点文本不能为空")
            try:
                weight = float(entry.get("weight", 1.0))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"第 {idx} 条要点权重必须是数字") from exc
            if not 0.5 <= weight <= 5.0:
                raise ValueError(f"第 {idx} 条要点权重需在 0.5-5 之间")
            normalized.append(
                {
                    "point_id": f"p{idx}",
                    "text": text,
                    "weight": weight,
                    "is_required": bool(entry.get("is_required", False)),
                }
            )

        active.execute(
            "UPDATE plan_items SET points = ? WHERE id = ?",
            (json.dumps(normalized, ensure_ascii=False), int(plan_id)),
        )
        if own:
            active.commit()
        return normalized
    finally:
        if own:
            active.close()

def failure_streak(
    training_id: int,
    item_key: str,
    *,
    conn: sqlite3.Connection | None = None,
) -> tuple[int, list[float | None]]:
    """连败纯函数（coach-memory）：最近判分作答按 id 倒序数前导 fail，pass 即止。

    口径与判分阈值天然统一（verdict=fail ⟺ score<0.8 或必答缺失，无新标准）；
    只数系统判分（source ∈ GRADED_STREAK_SOURCES）——自评无客观信号不计，
    practice-only 不落 attempts 天然不计。返回 (连续 fail 次数, 连败内历次
    score 时间正序)。该数据同时供回炉/调度 backlog 消费（本 change 只产出）。
    """
    active = conn if conn is not None else get_connection()
    own = conn is None
    try:
        placeholders = ", ".join("?" for _ in GRADED_STREAK_SOURCES)
        rows = active.execute(
            f"SELECT result, score FROM practice_attempts "
            f"WHERE training_id = ? AND item_key = ? AND source IN ({placeholders}) "
            f"ORDER BY id DESC",
            (int(training_id), str(item_key), *GRADED_STREAK_SOURCES),
        ).fetchall()
    finally:
        if own:
            active.close()
    streak = 0
    scores: list[float | None] = []
    for row in rows:
        if str(row["result"]) != "fail":
            break
        streak += 1
        scores.append(float(row["score"]) if row["score"] is not None else None)
    scores.reverse()
    return streak, scores


def coach_hint_text(streak: int, scores: list[float | None]) -> str:
    """连败提示模板文案（纯规则，零 LLM）。未达阈值返回空串。"""
    if streak < COACH_HINT_STREAK_THRESHOLD:
        return ""
    shown = "、".join(f"{s:.2f}" if s is not None else "—" for s in scores) or "—"
    return (
        f"这道题已连续 {streak} 次未通过（历次得分：{shown}）。"
        "这更像理解有偏差而不是手生——建议打开深度解析，看看几次错误的共同错因。"
    )


def submit_answer(
    plan_id: int,
    answer: str,
    *,
    today: Any = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """提交作答 → 系统判分 → 记录客观表现 → 标记练过。

    **判分不可用时不会伪造对错**：答案照存，但返回 `graded=False`，
    不写 `practice_attempts`（客观表现宁缺勿假），页面上会显示参考答案让用户自己核对。
    """
    text = str(answer or "").strip()
    if not text:
        raise ValueError("作答不能为空")
    question = ensure_question(plan_id, conn=conn)
    active = _connect(conn)
    own = conn is None
    try:
        context = _task_context(active, plan_id)
        if context is None:
            raise ValueError(f"plan item not found: {plan_id}")
        context["question"] = question["question"]
        context["reference_answer"] = question["reference_answer"]
        # ensure_question 可能刚固化了要点清单，这里以最新落库值为准
        context["points"] = question.get("points") or context.get("points")

        active.execute(
            "UPDATE plan_items SET answer_text = ? WHERE id = ?", (text, int(plan_id))
        )
        if own:
            active.commit()

        graded_result = _grade_answer(context, text)
        graded = graded_result["graded"]
        verdict = graded_result["verdict"]
        reason = graded_result["reason"]
        graded_by = graded_result.get("graded_by") or "llm"
        training_id = int(context["training_id"])
        item_key = str(context["item_key"])
        mastered = False

        if graded:
            active.execute(
                "UPDATE plan_items SET verdict = ?, graded_by = ?, graded_at = ? WHERE id = ?",
                (verdict, graded_by, _now(), int(plan_id)),
            )
            if own:
                active.commit()
            attempt_service.record_attempt(
                training_id,
                item_key,
                verdict,
                plan_id=int(plan_id),
                round_index=int(context.get("round_index") or 0) or None,
                # 判分来源：self=自评 / quiz=测验 / llm=模型判分 / rule=客观题确定性判分
                source=graded_by,
                answer_text=answer,
                score=graded_result["score"],
                point_results=graded_result["point_results"],
                conn=active,
            )
            mastered = attempt_service.mark_mastered_if_ready(training_id, item_key, conn=active)
        else:
            active.execute(
                "UPDATE plan_items SET graded_by = 'unavailable' WHERE id = ?", (int(plan_id),)
            )

        # 连败反馈（coach-memory）：响应附加字段，只加键不改键。
        # streak 读同事务内的最新作答；提示只在本次判分成功时给（未判分无新信号）。
        from src.services import preferences_service

        streak_value, streak_scores = failure_streak(training_id, item_key, conn=active)
        coach_hint = ""
        if graded and streak_value >= COACH_HINT_STREAK_THRESHOLD:
            if preferences_service.is_coach_hint_enabled(conn=active):
                coach_hint = coach_hint_text(streak_value, streak_scores)

        # 不论判分是否成功，"练过"都成立（用户确实做了这道题），题库也随之登记
        plan_service.complete_tasks(
            [int(plan_id)], completed=True, today=today or local_today(), conn=active
        )
        if own:
            active.commit()
    finally:
        if own:
            active.close()

    return {
        "graded": graded,
        "verdict": verdict if graded else None,
        "reason": reason,
        "score": graded_result["score"],
        "point_results": graded_result["point_results"],
        "reference_answer": question["reference_answer"],
        "question_source": question.get("source"),
        "mastered": mastered,
        # 附加字段（coach-memory）：连败次数与提示；既有键一个不动
        "failure_streak": streak_value,
        "coach_hint": coach_hint,
    }


def mark_practiced_only(
    plan_id: int, *, today: Any = None, conn: sqlite3.Connection | None = None
) -> None:
    """只标记"练过"（不判分、不留客观记录）——用于"只读了一遍/背了一遍"的场景。"""
    plan_service.complete_tasks(
        [int(plan_id)], completed=True, today=today or local_today(), conn=conn
    )


__all__ = [
    "COACH_HINT_STREAK_THRESHOLD",
    "GRADED_STREAK_SOURCES",
    "coach_hint_text",
    "ensure_question",
    "failure_streak",
    "mark_practiced_only",
    "submit_answer",
]
