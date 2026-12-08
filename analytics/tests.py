import csv
import json
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db.models import F
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import APIKey, RequestLog
from accounts.services import mock_completion

from .models import UsageLimit

ROUTER_CALLS = []


def counting_router(prompt, priority):
    """The mock router, but it records each call so tests can see when the model was skipped."""
    ROUTER_CALLS.append(prompt)
    return mock_completion(prompt)


class AnalyticsTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@illinois.edu", "s3cure-pass-123")
        self.other = User.objects.create_user("bob", "bob@illinois.edu", "s3cure-pass-123")
        self.add_log(self.user, "success", "model-a", "0.002000", 400)
        self.add_log(self.user, "cached", "model-a", "0", 10)
        self.add_log(self.user, "success", "model-b", "0.010000", 900)
        self.add_log(self.other, "success", "model-a", "5.000000", 100)
        self.client.force_login(self.user)

    def add_log(self, user, status, model, cost, latency, days_ago=0):
        log = RequestLog.objects.create(
            user=user, source="api", prompt="hi", status=status,
            model_used=model, cost_usd=Decimal(cost), latency_ms=latency,
        )
        if days_ago:  # created_at is set on insert, so move it afterwards
            RequestLog.objects.filter(pk=log.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
        return log


class DashboardTests(AnalyticsTestCase):
    def test_requires_login(self):
        self.client.logout()
        url = reverse("analytics:dashboard")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_totals_use_only_own_requests(self):
        summary = self.client.get(reverse("analytics:dashboard")).context["summary"]
        self.assertEqual(summary["requests"], 3)
        self.assertEqual(summary["cost"], Decimal("0.012"))
        self.assertEqual(summary["avg_latency_ms"], 437)
        self.assertEqual(summary["cache_hit_rate"], 33)
        self.assertEqual([row["model_used"] for row in summary["per_model"]], ["model-b", "model-a"])
        self.assertEqual(summary["per_day"][-1]["requests"], 3)

    def test_range_filter(self):
        self.add_log(self.user, "success", "model-a", "0.001000", 300, days_ago=10)
        week = self.client.get(reverse("analytics:dashboard")).context
        month = self.client.get(reverse("analytics:dashboard"), {"days": 30}).context
        self.assertEqual((week["days"], week["summary"]["requests"]), (7, 3))
        self.assertEqual((month["days"], month["summary"]["requests"]), (30, 4))
        self.assertEqual(len(month["summary"]["per_day"]), 30)

    def test_bad_range_falls_back_to_7_days(self):
        response = self.client.get(reverse("analytics:dashboard"), {"days": "abc"})
        self.assertEqual(response.context["days"], 7)

    def test_csv_has_only_own_rows(self):
        response = self.client.get(reverse("analytics:export_csv"), {"days": 7})
        self.assertEqual(response["Content-Type"], "text/csv")
        rows = list(csv.reader(response.content.decode().splitlines()))
        self.assertEqual(rows[0][:2], ["created_at", "source"])
        self.assertEqual(len(rows), 4)
        self.assertNotIn("5.000000", response.content.decode())


class LimitsTests(AnalyticsTestCase):
    def post(self, **overrides):
        data = {"requests_per_minute": 30, "monthly_budget_usd": "5.00", "cache_enabled": "on", "cache_ttl_minutes": 15}
        data.update(overrides)
        return self.client.post(reverse("analytics:limits"), data, follow=True)

    def test_first_visit_creates_defaults(self):
        response = self.client.get(reverse("analytics:limits"))
        limit = UsageLimit.objects.get(user=self.user)
        self.assertEqual((limit.requests_per_minute, limit.monthly_budget_usd), (60, Decimal("10.00")))
        self.assertContains(response, "0.012000 coins of 10.000000 coins")

    def test_valid_settings_are_saved(self):
        response = self.post()
        self.assertContains(response, "Settings saved.")
        limit = UsageLimit.objects.get(user=self.user)
        self.assertEqual((limit.requests_per_minute, limit.monthly_budget_usd, limit.cache_ttl_minutes), (30, Decimal("5.00"), 15))

    def test_bad_values_are_rejected(self):
        response = self.post(requests_per_minute=0, monthly_budget_usd="-1")
        self.assertContains(response, "Enter at least 1 request per minute.")
        self.assertContains(response, "Enter a monthly budget of at least 0.01.")
        self.assertContains(response, "of 10.000000 coins")  # the saved budget, not the rejected one
        self.assertEqual(UsageLimit.objects.get(user=self.user).monthly_budget_usd, Decimal("10.00"))

    def test_help_text_is_linked_to_its_input(self):
        response = self.client.get(reverse("analytics:limits"))
        self.assertContains(response, 'aria-describedby="id_monthly_budget_usd_helptext"')
        self.assertContains(response, 'id="id_monthly_budget_usd_helptext"')

    def test_month_summary_counts_cache_hits(self):
        month = self.client.get(reverse("analytics:limits")).context["month"]
        self.assertEqual((month["hits"], month["misses"]), (1, 2))
        self.assertEqual(month["saved"], Decimal("0.006"))  # one hit x average paid cost (0.012 / 2)


class HistoryModelFilterTests(AnalyticsTestCase):
    def test_filters_by_model_and_offers_only_own_models(self):
        self.add_log(self.other, "success", "model-z", "0", 10)
        response = self.client.get(reverse("accounts:history"), {"model": "model-a"})
        self.assertEqual([log.model_used for log in response.context["logs"]], ["model-a", "model-a"])
        choices = [value for value, _ in response.context["filter_form"].fields["model"].choices]
        self.assertEqual(choices, ["", "model-a", "model-b"])

    def test_unknown_model_shows_unfiltered_history(self):
        response = self.client.get(reverse("accounts:history"), {"model": "model-z"})
        self.assertEqual(len(response.context["logs"]), 3)

    def test_dashboard_links_each_model_to_its_history(self):
        response = self.client.get(reverse("analytics:dashboard"))
        self.assertContains(response, f"{reverse('accounts:history')}?model=model-a&amp;date_from=")


@override_settings(MODELMESH_PROVIDER="mock", MODELMESH_ROUTER="analytics.tests.counting_router")
class LimitAndCacheTests(TestCase):
    def setUp(self):
        ROUTER_CALLS.clear()
        self.user = User.objects.create_user("carol", "carol@illinois.edu", "s3cure-pass-123")
        self.client.force_login(self.user)
        _, self.raw_key = APIKey.generate(self.user, "Test key")
        self.limits = UsageLimit.objects.create(user=self.user)

    def set_limits(self, **values):
        UsageLimit.objects.filter(pk=self.limits.pk).update(**values)

    def api(self, prompt="What is 2+2?", priority="balanced"):
        return self.client.post(
            reverse("accounts:api_chat"),
            data=json.dumps({"prompt": prompt, "priority": priority}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.raw_key}",
        )

    def add_log(self, prompt="An earlier prompt", status="success", cost="0", priority="balanced", minutes_ago=0):
        log = RequestLog.objects.create(
            user=self.user, source="api", prompt=prompt, priority=priority, status=status,
            response="An earlier answer", provider="lumen", model_used="model-a",
            input_tokens=10, output_tokens=20, cost_usd=Decimal(cost),
        )
        if minutes_ago:
            RequestLog.objects.filter(pk=log.pk).update(created_at=timezone.now() - timedelta(minutes=minutes_ago))
        return log

    # Rate limit

    def test_api_answers_429_over_the_rate_limit(self):
        self.set_limits(requests_per_minute=2)
        self.add_log("one")
        self.add_log("two")
        response = self.api()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["limit"], "rate")
        self.assertIn("Rate limit reached: 2 requests per minute", response.json()["error"])
        self.assertTrue(1 <= int(response["Retry-After"]) <= 60)
        self.assertEqual(RequestLog.objects.filter(user=self.user).count(), 2)  # refused requests are not saved
        self.assertEqual(ROUTER_CALLS, [])

    def test_requests_older_than_a_minute_do_not_count(self):
        self.set_limits(requests_per_minute=1)
        self.add_log("old", minutes_ago=2)
        self.assertEqual(self.api().status_code, 200)

    def test_playground_shows_the_limit_error_with_429(self):
        self.set_limits(requests_per_minute=1)
        self.add_log("one")
        response = self.client.post(reverse("accounts:playground"), {"prompt": "Hello", "priority": "balanced"})
        self.assertContains(response, "Rate limit reached: 1 request per minute", status_code=429)
        self.assertEqual(RequestLog.objects.filter(user=self.user).count(), 1)

    # Monthly budget

    def test_budget_refuses_new_model_calls(self):
        self.set_limits(monthly_budget_usd=Decimal("0.01"))
        self.add_log(cost="0.020000")
        response = self.api()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["limit"], "budget")
        self.assertIn("you spent 0.020000 coins of 0.010000 coins", response.json()["error"])
        self.assertIn("1 (UTC)", response.json()["error"])
        self.assertGreater(int(response["Retry-After"]), 0)
        self.assertEqual(ROUTER_CALLS, [])

    def test_last_months_spending_does_not_count(self):
        self.set_limits(monthly_budget_usd=Decimal("0.01"))
        log = self.add_log(cost="5")
        last_month = timezone.localdate().replace(day=1) - timedelta(days=1)
        RequestLog.objects.filter(pk=log.pk).update(created_at=timezone.make_aware(datetime.combine(last_month, time(12))))
        self.assertEqual(self.api().status_code, 200)

    def test_cached_answers_still_work_over_the_budget(self):
        self.set_limits(monthly_budget_usd=Decimal("0.01"))
        self.add_log("What is 2+2?", cost="0.020000")
        response = self.api("What is 2+2?")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["cached"])

    # Response cache

    def test_same_prompt_and_priority_is_answered_from_the_cache(self):
        first = self.api("What is 2+2?").json()
        second = self.api("What is 2+2?").json()
        self.assertEqual(ROUTER_CALLS, ["What is 2+2?"])  # the model was called only once
        self.assertEqual((first["cached"], second["cached"]), (False, True))
        self.assertEqual(second["response"], first["response"])
        log = RequestLog.objects.get(pk=second["id"])
        self.assertEqual((log.status, log.cost_usd), ("cached", 0))
        self.assertIn(f"request #{first['id']}", log.routing_reason)

    def test_cache_skips_other_priorities_old_answers_and_errors(self):
        self.add_log("Q", priority="quality")
        self.add_log("Q", minutes_ago=61)  # the default cache time is 60 minutes
        self.add_log("Q", status="error")
        self.assertFalse(self.api("Q").json()["cached"])
        self.assertEqual(ROUTER_CALLS, ["Q"])

    def test_cache_hits_are_left_out_of_provider_stats(self):
        from providers.services import recent_stats

        self.add_log("Q")
        self.assertTrue(self.api("Q").json()["cached"])
        self.assertEqual(recent_stats()["lumen"]["requests"], 1)  # only the real call reached Lumen

    def test_cache_can_be_turned_off(self):
        self.set_limits(cache_enabled=False)
        self.add_log("Q")
        self.assertFalse(self.api("Q").json()["cached"])

    def test_clear_cache_stops_reusing_earlier_answers(self):
        self.add_log("Q", minutes_ago=1)
        response = self.client.post(reverse("analytics:clear_cache"), follow=True)
        self.assertContains(response, "Cache cleared.")
        self.assertFalse(self.api("Q").json()["cached"])
        # Answers saved after clearing are reused again. Moving the clear back one second keeps
        # this test independent of the clock's resolution.
        UsageLimit.objects.filter(pk=self.limits.pk).update(cache_cleared_at=F("cache_cleared_at") - timedelta(seconds=1))
        self.assertTrue(self.api("Q").json()["cached"])

    def test_clear_cache_needs_post_and_login(self):
        url = reverse("analytics:clear_cache")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertRedirects(self.client.post(url), f"{reverse('login')}?next={url}")
