import calendar
import enum
from datetime import date, timedelta

from app.core.exceptions import BadRequestException


class ReportPeriod(str, enum.Enum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"
    CUSTOM = "custom"


def resolve_date_range(
    period: ReportPeriod,
    start_date: date | None = None,
    end_date: date | None = None,
    reference_date: date | None = None,
) -> tuple[date, date]:
    """Resolve a standard dashboard/report period into an inclusive (start_date, end_date) pair."""
    ref = reference_date or date.today()

    if period == ReportPeriod.WEEKLY:
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
        return start, end

    if period == ReportPeriod.MONTHLY:
        last_day = calendar.monthrange(ref.year, ref.month)[1]
        return date(ref.year, ref.month, 1), date(ref.year, ref.month, last_day)

    if period == ReportPeriod.QUARTERLY:
        quarter_start_month = ((ref.month - 1) // 3) * 3 + 1
        quarter_end_month = quarter_start_month + 2
        last_day = calendar.monthrange(ref.year, quarter_end_month)[1]
        return date(ref.year, quarter_start_month, 1), date(ref.year, quarter_end_month, last_day)

    if period == ReportPeriod.YEARLY:
        return date(ref.year, 1, 1), date(ref.year, 12, 31)

    if period == ReportPeriod.CUSTOM:
        if start_date is None or end_date is None:
            raise BadRequestException("start_date and end_date are required when period is 'custom'")
        if start_date > end_date:
            raise BadRequestException("start_date cannot be after end_date")
        return start_date, end_date

    raise BadRequestException(f"Unsupported period: {period}")
