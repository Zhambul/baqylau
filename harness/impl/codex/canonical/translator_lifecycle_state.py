# Copyright (c) 2026 Zhambyl Yermagambet
"""Hold the correlation state of the Codex translator."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.codex.canonical import (
    translator_dependencies as dependencies,
    translator_lifecycle_runtime_dependencies as runtime_dependencies,
)

if TYPE_CHECKING:
    from harness.impl.codex.canonical import translator_plan_events


class _CodexTranslationState:
    """Hold the correlation state of the Codex translator, and release it for a finished session."""

    def __init__(
        self,
        rewind_continuity: dependencies.translator_codex_dependencies.RewindContinuity | None = None,
    ) -> None:
        """Initialize the object."""
        self._collaboration_calls: dict[
            tuple[str, str],
            tuple[
                str,
                dependencies.record_payload_namespaces.record_collaboration_registry.CollaborationArguments,
            ],
        ] = {}
        self._process_shells: dict[tuple[str, str], dependencies.translator_type_dependencies.ids.ShellId] = {}
        self._continuation_shells: dict[tuple[str, str], dependencies.translator_type_dependencies.ids.ShellId] = {}
        self._finished_shells: set[runtime_dependencies.translator_identity.SourceShellKey] = set()
        self._finished_shell_outcomes: set[runtime_dependencies.translator_identity.FinishedShellKey] = set()
        self._finished_skills: set[runtime_dependencies.translator_identity.SourceSkillKey] = set()
        # Announced background once. An exec that outlived its yield is reported
        # again by every continuation poll, and the fact is about the command,
        # not about the poll that observed it.
        self._backgrounded_shells: set[runtime_dependencies.translator_identity.SourceShellKey] = set()
        self._semantic_tool_calls: set[runtime_dependencies.translator_identity.SourceCallKey] = set()
        # A goal tool call that waits for its output, which normally carries the goal.
        self._goal_tool_calls: dict[
            runtime_dependencies.translator_identity.SourceCallKey,
            dependencies.record_canonical_namespaces.record_actor_records.GoalToolRecord,
        ] = {}
        self._call_records: dict[
            tuple[str, str],
            dependencies.record_canonical_namespaces.record_tool_records.ExecRecord
            | dependencies.record_canonical_namespaces.record_tool_records.ToolRecord
            | dependencies.record_canonical_namespaces.record_actor_records.ToolBatchRecord
            | dependencies.record_canonical_namespaces.record_interaction_records.AskRecord
            | None,
        ] = {}
        self._mcp_tool_outcomes: dict[tuple[str, str], dependencies.translator_domain_values.outcomes.Outcome] = {}
        # The results of a web search, for the open code mode call that made it.
        self._search_results: dict[tuple[str, str], str] = {}
        self._finished_tool_calls: set[runtime_dependencies.translator_identity.SourceCallKey] = set()
        self._plan_tasks: dict[
            tuple[str, str],
            tuple[dependencies.translator_domain_values.event_work.TaskChanged, ...],
        ] = {}
        self._goals: dict[str, dependencies.translator_domain_values.event_work.GoalChanged] = {}
        self._working_directories: dict[str, str] = {}
        # Codex's `turn_aborted` payload may omit `turn_id`.  One rollout file
        # carries at most one active turn, so retain the task-start identity by
        # source and use it to close that same turn when the terminal interrupt
        # record is sparse.
        self._active_turns: dict[str, dependencies.translator_id_dependencies.ids_conversation_types.CodexTurnId] = {}
        # The sources whose turn state this translator knows. A source that is
        # not here was partly read before a restart, so its open turn is only
        # in the file.
        self._turn_sources: set[str] = set()
        # The proposed plan of each thread that waits for its next turn start.
        self._open_plans: dict[
            translator_plan_events.PlanOwner, dependencies.translator_type_dependencies.ids.AttentionId,
        ] = {}
        self._compactions: dict[
            tuple[dependencies.translator_type_dependencies.ids.SessionId, str],
            tuple[int | None, int | None],
        ] = {}
        self._sources_by_session: dict[dependencies.translator_type_dependencies.ids.SessionId, set[str]] = {}
        self._selections = dependencies.translator_service_dependencies.SelectionSemantics()
        self._rewind_continuity = rewind_continuity or dependencies.translator_codex_dependencies.RewindContinuity()

    def _continued_from(
        self,
        raw_event: dependencies.translator_service_dependencies.raw_events.RawEvent,
        declared_from: str | None,
    ) -> dependencies.translator_type_dependencies.ids.SessionId | None:
        return self._rewind_continuity.resolve(
            raw_event.session_id,
            raw_event.terminal_window_id,
            declared_from=(
                None
                if declared_from is None
                else dependencies.translator_id_dependencies.ids_session.session_id_from_codex(
                    dependencies.translator_id_dependencies.ids_session_types.CodexSessionId(declared_from),
                )
            ),
        )

    def _release_shell_state(self, sources: set[str]) -> None:
        """Release shell correlation for source files."""
        runtime_dependencies.translator_indexes.drop_source_keys(self._process_shells, sources)
        runtime_dependencies.translator_indexes.drop_source_keys(self._continuation_shells, sources)
        self._finished_shells = {key for key in self._finished_shells if key.source_key not in sources}
        self._finished_shell_outcomes = {key for key in self._finished_shell_outcomes if key.source_key not in sources}
        self._backgrounded_shells = {key for key in self._backgrounded_shells if key.source_key not in sources}

    def _release_tool_state(self, sources: set[str]) -> None:
        """Release tool correlation for source files."""
        runtime_dependencies.translator_indexes.drop_source_keys(self._collaboration_calls, sources)
        self._finished_skills = {key for key in self._finished_skills if key.source_key not in sources}
        self._semantic_tool_calls = {key for key in self._semantic_tool_calls if key.source_key not in sources}
        self._goal_tool_calls = {
            key: goal_call for key, goal_call in self._goal_tool_calls.items() if key.source_key not in sources
        }
        runtime_dependencies.translator_indexes.drop_source_keys(self._call_records, sources)
        runtime_dependencies.translator_indexes.drop_source_keys(self._mcp_tool_outcomes, sources)
        runtime_dependencies.translator_indexes.drop_source_keys(self._search_results, sources)
        self._finished_tool_calls = {key for key in self._finished_tool_calls if key.source_key not in sources}
        runtime_dependencies.translator_indexes.drop_source_keys(self._plan_tasks, sources)

    def _release_session_state(
        self,
        session_id: dependencies.translator_type_dependencies.ids.SessionId,
        sources: set[str],
    ) -> None:
        """Release state keyed by a session or its source files."""
        for source in sources:
            self._active_turns.pop(source, None)
        self._open_plans = {
            owner: attention_id for owner, attention_id in self._open_plans.items() if owner.session_id != session_id
        }
        self._turn_sources -= sources
        self._goals.pop(str(session_id), None)
        self._working_directories.pop(str(session_id), None)
        for key in tuple(self._compactions):
            if key[0] == session_id:
                self._compactions.pop(key, None)
        self._selections.release_session(session_id)
        self._rewind_continuity.release(session_id)
