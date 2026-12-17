import type {
  ApplicationInsights,
  DailySessionCount,
  InsightUsage,
  InsightWindow,
} from '../../stats/model';
import type { components } from '../generated/schema';

type Schemas = components['schemas'];

function daily(wire: Schemas['DailySessionCountResponse']): DailySessionCount {
  return { date: wire.date, sessionCount: wire.session_count };
}

function usage(
  wire: Schemas['InsightWindowResponse'] | Schemas['ProjectInsightsResponse'],
): InsightUsage {
  return {
    tokenCount: wire.token_count,
    costInUsd: wire.cost_in_usd,
    estimatedCostInUsd: wire.estimated_cost_in_usd,
    unpricedTokenCount: wire.unpriced_token_count,
  };
}

function window(wire: Schemas['InsightWindowResponse']): InsightWindow {
  return {
    sessionCount: wire.session_count,
    activeSessionCount: wire.active_session_count,
    finishedSessionCount: wire.finished_session_count,
    ...usage(wire),
    sessionsWithTokens: wire.sessions_with_tokens,
    errorCount: wire.error_count,
    projects: wire.projects.map((project) => ({
      workingDirectory: project.working_directory,
      name: project.name,
      sessionCount: project.session_count,
    })),
  };
}

export function translateInsights(
  wire: Schemas['ApplicationInsightsResponse'],
): ApplicationInsights {
  return {
    generatedAt: wire.generated_at,
    localDate: wire.local_date,
    totalSessionCount: wire.total_session_count,
    dailySessions: wire.daily_sessions.map(daily),
    hourlySessions: wire.hourly_sessions.map((row) => ({
      dayOfWeek: row.day_of_week,
      hour: row.hour,
      sessionCount: row.session_count,
    })),
    lastSevenDays: window(wire.last_seven_days),
    lastThirtyDays: window(wire.last_thirty_days),
    allTime: window(wire.all_time),
    projects: wire.projects.map((project) => ({
      workingDirectory: project.working_directory,
      name: project.name,
      sessionCount: project.session_count,
      ...usage(project),
      errorCount: project.error_count,
      lastSessionAt: project.last_session_at,
      dailySessions: project.daily_sessions.map(daily),
    })),
  };
}
