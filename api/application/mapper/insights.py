# Copyright (c) 2026 Zhambyl Yermagambet
"""Insight aggregates to the insights page's models."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api.application.models.insights.application_insights_response import (
    ApplicationInsightsResponse,
    DailySessionCountResponse,
    HourlySessionCountResponse,
    InsightProjectSummaryResponse,
    InsightWindowResponse,
    ProjectInsightsResponse,
)

if TYPE_CHECKING:
    from app.services.insight_models import ApplicationInsights, DailySessionCount, InsightWindow


def daily_sessions(counts: tuple[DailySessionCount, ...]) -> tuple[DailySessionCountResponse, ...]:
    """Return the daily sessions.

    Returns:
        Daily sessions.

    """
    return tuple(DailySessionCountResponse(date=day.date, session_count=day.session_count) for day in counts)


def insight_window(insight_window: InsightWindow) -> InsightWindowResponse:
    """Return the insight window.

    Returns:
        Insight window.

    """
    return InsightWindowResponse(
        session_count=insight_window.session_count,
        active_session_count=insight_window.active_session_count,
        finished_session_count=insight_window.finished_session_count,
        sessions_with_tokens=insight_window.sessions_with_tokens,
        token_count=insight_window.usage.token_count,
        cost_in_usd=insight_window.usage.cost_in_usd,
        estimated_cost_in_usd=insight_window.usage.estimated_cost_in_usd,
        unpriced_token_count=insight_window.usage.unpriced_token_count,
        error_count=insight_window.error_count,
        projects=tuple(
            InsightProjectSummaryResponse(
                working_directory=project.working_directory,
                name=project.name,
                session_count=project.session_count,
            )
            for project in insight_window.projects
        ),
    )


def application_insights(application_insights: ApplicationInsights) -> ApplicationInsightsResponse:
    """Return the application insights.

    Returns:
        Application insights.

    """
    return ApplicationInsightsResponse(
        generated_at=application_insights.generated_at,
        local_date=application_insights.local_date,
        total_session_count=application_insights.total_session_count,
        daily_sessions=daily_sessions(application_insights.daily_sessions),
        hourly_sessions=tuple(
            HourlySessionCountResponse(
                day_of_week=hour.day_of_week,
                hour=hour.hour,
                session_count=hour.session_count,
            )
            for hour in application_insights.hourly_sessions
        ),
        last_seven_days=insight_window(application_insights.last_seven_days),
        last_thirty_days=insight_window(application_insights.last_thirty_days),
        all_time=insight_window(application_insights.all_time),
        projects=tuple(
            ProjectInsightsResponse(
                working_directory=project.working_directory,
                name=project.name,
                session_count=project.session_count,
                token_count=project.usage.token_count,
                cost_in_usd=project.usage.cost_in_usd,
                estimated_cost_in_usd=project.usage.estimated_cost_in_usd,
                unpriced_token_count=project.usage.unpriced_token_count,
                error_count=project.error_count,
                last_session_at=project.last_session_at,
                daily_sessions=daily_sessions(project.daily_sessions),
            )
            for project in application_insights.projects
        ),
    )
