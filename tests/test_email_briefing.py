"""Tests for email connector and briefing engine."""

from __future__ import annotations

import pytest
from datetime import datetime, time as dt_time
from unittest.mock import AsyncMock, MagicMock, patch

from alfred.connectors.email import EmailConnector, EmailConfig, EmailMessage
from alfred.scheduling.briefing_engine import (
    BriefingEngine,
    BriefingType,
    BriefingSchedule,
    BriefingContext,
    get_briefing_engine,
    reset_briefing_engine,
)
from alfred.scheduling.briefing_schedule import (
    BriefingSchedule as TZBriefingSchedule,
    get_nigeria_schedule,
    get_schedule_for_timezone,
    get_upcoming_briefings,
)


class TestEmailConnector:
    """Test email connector (unit tests with mocks)."""

    def test_email_config_creation(self):
        config = EmailConfig(
            user="test@gmail.com",
            app_password="apppass",
            imap_server="imap.gmail.com",
            imap_port=993,
            smtp_server="smtp.gmail.com",
            smtp_port=587,
        )
        assert config.user == "test@gmail.com"
        assert config.imap_port == 993

    def test_email_message_creation(self):
        msg = EmailMessage(
            uid="123",
            subject="Test Subject",
            sender="sender@example.com",
            recipient="me@example.com",
            date=datetime.now(),
            body_text="Test body",
            body_html="<p>Test body</p>",
            is_read=False,
            is_flagged=True,
            labels=["INBOX", "IMPORTANT"],
            attachments=[{"filename": "test.pdf", "size": 1024}],
        )
        assert msg.uid == "123"
        assert msg.subject == "Test Subject"
        assert "INBOX" in msg.labels

    def test_health_check_without_connection(self):
        """Health check should work without actual connection."""
        connector = EmailConnector(
            user="test@gmail.com",
            app_password="apppass",
        )
        # Should not crash, returns False without real connection
        result = connector.health_check()
        assert isinstance(result, bool)

    def test_connector_initialization(self):
        connector = EmailConnector(
            user="test@gmail.com",
            app_password="apppass",
        )
        assert connector.config.user == "test@gmail.com"
        assert connector.config.app_password == "apppass"
        assert connector._imap is None
        assert connector._smtp is None


class TestBriefingSchedule:
    """Test timezone-aware briefing schedule."""

    def test_nigeria_schedule_defaults(self):
        schedule = get_nigeria_schedule()
        assert schedule.timezone == "Africa/Lagos"
        assert schedule.morning_time == dt_time(7, 0)
        assert schedule.midday_time == dt_time(12, 0)
        assert schedule.evening_time == dt_time(18, 0)
        assert schedule.daily_digest_time == dt_time(22, 0)
        assert schedule.nudge_start_hour == 8
        assert schedule.nudge_end_hour == 22
        assert schedule.nudge_probability == 0.15

    def test_schedule_now(self):
        schedule = get_nigeria_schedule()
        now = schedule.now()
        assert isinstance(now, datetime)
        assert now.tzinfo is not None

    def test_today_briefing_times(self):
        schedule = get_nigeria_schedule()
        morning = schedule.today_morning()
        midday = schedule.today_midday()
        evening = schedule.today_evening()
        digest = schedule.today_daily_digest()

        assert morning.time() == dt_time(7, 0)
        assert midday.time() == dt_time(12, 0)
        assert evening.time() == dt_time(18, 0)
        assert digest.time() == dt_time(22, 0)

    def test_next_briefing_time(self):
        schedule = get_nigeria_schedule()
        next_time = schedule.next_briefing_time()
        assert isinstance(next_time, datetime)
        assert next_time > schedule.now()

    def test_is_nudge_hour(self):
        schedule = get_nigeria_schedule()
        # Mock a time within nudge hours
        from datetime import datetime, time as dt_time
        mock_10am = datetime.combine(datetime.now().date(), dt_time(10, 0))
        mock_10am = mock_10am.replace(tzinfo=schedule.tz)
        assert schedule.is_nudge_hour(mock_10am) is True

        # Mock a time outside nudge hours
        mock_6am = datetime.combine(datetime.now().date(), dt_time(6, 0))
        mock_6am = mock_6am.replace(tzinfo=schedule.tz)
        assert schedule.is_nudge_hour(mock_6am) is False

    def test_get_schedule_summary(self):
        schedule = get_nigeria_schedule()
        summary = schedule.get_schedule_summary()
        assert "timezone" in summary
        assert "morning" in summary
        assert "nudge_window" in summary
        assert summary["nudge_probability"] == "15% per hour"

    def test_get_schedule_for_timezone(self):
        nigeria = get_schedule_for_timezone("Africa/Lagos")
        assert nigeria.timezone == "Africa/Lagos"

        # Unknown timezone should fall back to Nigeria
        unknown = get_schedule_for_timezone("Unknown/Timezone")
        assert unknown.timezone == "Africa/Lagos"

    def test_get_upcoming_briefings(self):
        schedule = get_nigeria_schedule()
        briefings = get_upcoming_briefings(schedule, hours_ahead=24)
        assert isinstance(briefings, list)
        for b in briefings:
            assert "type" in b
            assert "time" in b
            assert "in_hours" in b


class TestBriefingEngine:
    """Test briefing engine."""

    def setup_method(self):
        reset_briefing_engine()

    def test_briefing_type_enum(self):
        assert BriefingType.MORNING.value == "morning"
        assert BriefingType.MIDDAY.value == "midday"
        assert BriefingType.EVENING.value == "evening"
        assert BriefingType.DAILY_DIGEST.value == "daily_digest"
        assert BriefingType.RANDOM_NUDGE.value == "random_nudge"
        assert BriefingType.CONTEXTUAL.value == "contextual"

    def test_briefing_context_creation(self):
        ctx = BriefingContext(
            briefing_type=BriefingType.MORNING,
            timestamp=datetime.now(),
            user_data={"test": "data"},
            calendar_events=[{"title": "Meeting", "time": "10:00"}],
            recent_emails=[{"subject": "Test"}],
            tasks=[{"title": "Task 1"}],
            notes=["Note 1"],
            metrics={"revenue": 1000},
        )
        assert ctx.briefing_type == BriefingType.MORNING
        assert ctx.user_data["test"] == "data"
        assert len(ctx.calendar_events) == 1

    def test_briefing_schedule_dataclass(self):
        sched = BriefingSchedule(
            briefing_type=BriefingType.MORNING,
            time=dt_time(7, 0),
            enabled=True,
            prompt_template="Test {date}",
            model="test-model",
            provider="test-provider",
        )
        assert sched.briefing_type == BriefingType.MORNING
        assert sched.time == dt_time(7, 0)
        assert sched.enabled is True

    def test_briefing_result_dataclass(self):
        from alfred.scheduling.briefing_engine import BriefingResult
        result = BriefingResult(
            briefing_type=BriefingType.MORNING,
            content="Test briefing content",
            timestamp=datetime.now(),
            metadata={"provider": "anthropic", "model": "claude-sonnet-4"},
        )
        assert result.briefing_type == BriefingType.MORNING
        assert result.content == "Test briefing content"
        assert result.metadata["provider"] == "anthropic"

    def test_briefing_engine_creation(self):
        engine = BriefingEngine()
        assert engine is not None
        assert len(engine.schedules) == 4  # MORNING, MIDDAY, EVENING, DAILY_DIGEST
        assert engine.nudge_probability == 0.15
        assert engine.nudge_hours == (8, 22)

    def test_briefing_engine_schedules(self):
        engine = BriefingEngine()
        assert BriefingType.MORNING in engine.schedules
        assert BriefingType.MIDDAY in engine.schedules
        assert BriefingType.EVENING in engine.schedules
        assert BriefingType.DAILY_DIGEST in engine.schedules

        for sched in engine.schedules.values():
            assert sched.enabled is True
            assert sched.prompt_template != ""
            assert sched.model != ""
            assert sched.provider != ""

    def test_add_callback(self):
        engine = BriefingEngine()
        callback_called = []

        def callback(result):
            callback_called.append(result)

        engine.add_callback(callback)
        assert len(engine._callbacks) == 1

    def test_set_context_provider(self):
        engine = BriefingEngine()

        def provider():
            return {"test": "data"}

        engine.set_context_provider("custom", provider)
        assert "custom" in engine.context_providers

    def test_get_briefing_engine_singleton(self):
        engine1 = get_briefing_engine()
        engine2 = get_briefing_engine()
        assert engine1 is engine2

    def test_reset_briefing_engine(self):
        engine1 = get_briefing_engine()
        reset_briefing_engine()
        engine2 = get_briefing_engine()
        assert engine1 is not engine2


class TestBriefingTemplates:
    """Test briefing prompt templates."""

    def test_morning_template(self):
        engine = BriefingEngine()
        sched = engine.schedules[BriefingType.MORNING]
        assert "priorities" in sched.prompt_template.lower()
        assert "calendar" in sched.prompt_template.lower()
        assert "emails" in sched.prompt_template.lower()

    def test_midday_template(self):
        engine = BriefingEngine()
        sched = engine.schedules[BriefingType.MIDDAY]
        assert "progress" in sched.prompt_template.lower()
        assert "afternoon" in sched.prompt_template.lower()

    def test_evening_template(self):
        engine = BriefingEngine()
        sched = engine.schedules[BriefingType.EVENING]
        assert "accomplished" in sched.prompt_template.lower()
        assert "tomorrow" in sched.prompt_template.lower()

    def test_daily_digest_template(self):
        engine = BriefingEngine()
        sched = engine.schedules[BriefingType.DAILY_DIGEST]
        assert "executive summary" in sched.prompt_template.lower()
        assert "accomplishments" in sched.prompt_template.lower()

    def test_nudge_templates(self):
        engine = BriefingEngine()
        assert len(engine.nudge_templates) > 0
        for t in engine.nudge_templates:
            assert len(t) > 10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])