from decimal import Decimal

import pytest

from app.config import RunLimits, SiteLimits
from app.site_limits import Refusal, SiteUsage, refusal


def check(by_user=0, last_hour=0, running=0, today="0") -> Refusal | None:
    usage = SiteUsage(by_user, last_hour, running, Decimal(today))
    return refusal(usage, SiteLimits(), RunLimits())


@pytest.mark.parametrize(
    ("allowed", "refused", "reason"),
    [
        ({"by_user": 4}, {"by_user": 5}, Refusal.USER_LIMIT),
        ({"last_hour": 9}, {"last_hour": 10}, Refusal.HOURLY_LIMIT),
        ({"today": "0.95"}, {"today": "0.951"}, Refusal.DAILY_COST),
        ({"running": 19}, {"running": 20}, Refusal.DAILY_COST),
        ({"today": "0.90", "running": 1}, {"today": "0.90", "running": 2}, Refusal.DAILY_COST),
    ],
)
def test_limit(allowed, refused, reason):
    assert check(**allowed) is None
    assert check(**refused) == reason
