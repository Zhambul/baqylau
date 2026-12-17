# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide global application preference write routes."""

from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from api.application.models.preferences.global_notifications_request import GlobalNotificationsRequest
from api.application.models.preferences.harness_visibility_request import HarnessVisibilityRequest
from api.application.models.preferences.hidden_directories_response import HiddenDirectoriesResponse
from api.application.models.preferences.hide_directory_request import HideDirectoryRequest
from api.application.models.preferences.presence_request import PresenceRequest
from api.application.models.preferences.push_subscription_request import PushSubscriptionRequest
from api.application.models.preferences.theme_request import ThemeRequest
from api.common.models.replies.saved_response import SavedResponse
from app.provider_application_preferences import ApplicationPreferences
from dashboard.services.preference_models import BrowserPresence, BrowserPushSubscription
from domain.ids import DeviceId, HarnessName, SessionId
from domain.preferences import ThemeSetting

router = APIRouter()


@router.post("/api/application/theme")
def set_dashboard_theme(theme_request: ThemeRequest, application_preferences: ApplicationPreferences) -> ThemeSetting:
    """Set the dashboard theme on all devices.

    Returns:
        The saved theme and its revision.

    """
    return application_preferences.set_theme(theme_request.theme)


@router.post("/api/application/harness-visibility")
def set_harness_visibility(
    harness_visibility_request: HarnessVisibilityRequest,
    application_preferences: ApplicationPreferences,
) -> SavedResponse:
    """Show or hide one harness on all devices.

    Returns:
        Confirmation that the setting was saved.

    """
    application_preferences.set_harness_enabled(
        HarnessName(harness_visibility_request.harness), enabled=harness_visibility_request.enabled,
    )
    return SavedResponse()


@router.post("/api/application/notifications")
def set_global_notifications(
    global_notifications_request: GlobalNotificationsRequest,
    application_preferences: ApplicationPreferences,
) -> SavedResponse:
    """Set global notifications.

    Returns:
        The saved response.

    """
    application_preferences.set_notifications_enabled(enabled=global_notifications_request.enabled)
    return SavedResponse()


@router.post("/api/application/hidden-directories")
def hide_directory(
    hide_directory_request: HideDirectoryRequest,
    application_preferences: ApplicationPreferences,
) -> HiddenDirectoriesResponse:
    """Hide one project directory.

    Returns:
        The hidden directory response.

    Raises:
        HTTPException: If the directory has an active session.

    """
    try:
        hidden = application_preferences.hide_directory(hide_directory_request.working_directory)
    except ValueError as error:
        raise HTTPException(HTTPStatus.CONFLICT, str(error)) from error
    return HiddenDirectoriesResponse(hidden=hidden)


@router.post("/api/application/push-subscriptions")
def register_push_subscription(
    push_subscription_request: PushSubscriptionRequest,
    application_preferences: ApplicationPreferences,
) -> SavedResponse:
    """Register a browser push subscription.

    Returns:
        The saved response.

    """
    subscription = push_subscription_request.subscription
    application_preferences.register_push_subscription(
        BrowserPushSubscription(
            subscription.endpoint,
            subscription.keys.p256dh,
            subscription.keys.auth,
            DeviceId(push_subscription_request.device_id),
            push_subscription_request.device_label or None,
        ),
    )
    return SavedResponse()


@router.post("/api/application/presence")
def report_presence(
    presence_request: PresenceRequest,
    application_preferences: ApplicationPreferences,
) -> SavedResponse:
    """Record browser presence.

    Returns:
        The saved response.

    """
    session_id = SessionId(presence_request.session_id) if presence_request.session_id else None
    application_preferences.report_presence(
        BrowserPresence(DeviceId(presence_request.device_id), session_id, presence_request.away),
    )
    return SavedResponse()
