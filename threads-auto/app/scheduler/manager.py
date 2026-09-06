"""APScheduler 구성.

예약 데이터 자체는 DB(content_items.scheduled_at)에 있으므로
스케줄러 잡스토어를 영속화할 필요가 없다. 재시작하면 정적 잡을 다시 등록하고,
DB 를 읽어 밀린 예약을 이어서 처리한다(= 재시작 안전).
"""
from __future__ import annotations

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import settings
from app.logging_config import get_logger
from app.scheduler import jobs
from app.utils.timeutil import TZ

logger = get_logger("scheduler.manager")

_scheduler: BackgroundScheduler | None = None

JOB_DEFS = [
    # (id, 설명, 트리거, 함수)
    ("tick_publish", "예약 게시 확인", None, jobs.tick_publish),
    ("plan_schedule", "예약 슬롯 배정", CronTrigger(minute="*/20", timezone=TZ), jobs.plan_schedule),
    ("plan_midnight", "자정 예약 재계획", CronTrigger(hour=0, minute=5, timezone=TZ), jobs.plan_schedule),
    ("refill_queue", "콘텐츠 큐 충전", CronTrigger(minute="7,37", timezone=TZ), jobs.refill_queue),
    ("refresh_token", "토큰 갱신", CronTrigger(hour=4, minute=10, timezone=TZ), jobs.refresh_token),
    ("check_quota", "게시 쿼터 확인", CronTrigger(hour="*/6", minute=15, timezone=TZ), jobs.check_quota),
    ("housekeeping", "잠금 정리", CronTrigger(minute="*/10", timezone=TZ), jobs.housekeeping),
]


def get_scheduler() -> BackgroundScheduler | None:
    return _scheduler


def start_scheduler() -> BackgroundScheduler | None:
    global _scheduler
    if not settings.scheduler_enabled:
        logger.warning("SCHEDULER_ENABLED=false 이므로 스케줄러를 시작하지 않는다.")
        return None
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(
        timezone=TZ,
        executors={"default": ThreadPoolExecutor(4)},
        job_defaults={
            # 프로세스가 잠깐 멈춰 놓친 실행은 합쳐서 한 번만 돌린다.
            "coalesce": True,
            "max_instances": 1,
            # 재시작 직후 밀린 잡도 5분 안쪽이면 실행한다.
            "misfire_grace_time": 300,
        },
    )

    for job_id, name, trigger, fn in JOB_DEFS:
        if trigger is None:
            trigger = IntervalTrigger(seconds=settings.tick_interval_seconds, timezone=TZ)
        _scheduler.add_job(fn, trigger=trigger, id=job_id, name=name, replace_existing=True)

    _scheduler.start()
    logger.info(
        "스케줄러 시작 (타임존 %s, 등록 잡 %d개, tick %d초)",
        settings.timezone, len(JOB_DEFS), settings.tick_interval_seconds,
    )

    # 기동 직후 한 번은 즉시 정리/계획을 돌려 밀린 예약을 살린다.
    jobs.housekeeping()
    jobs.plan_schedule()
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("스케줄러를 종료했다.")
    _scheduler = None


def job_status() -> list[dict]:
    """관리자 페이지에 보여줄 잡 목록."""
    if _scheduler is None or not _scheduler.running:
        return []
    out = []
    for job in _scheduler.get_jobs():
        out.append(
            {
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger),
            }
        )
    return out
