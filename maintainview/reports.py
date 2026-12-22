"""月次レポートの集計（管理者・クライアント共通）。"""
import datetime

from .models import MaintenanceLog, Notice, Site
from .utils import get_alert_level, get_month_range, get_prev_next_month, normalize_month


def build_monthly_report(client, month=None):
    month = normalize_month(month)
    start_date, end_date = get_month_range(month)
    prev_month, next_month = get_prev_next_month(month)

    logs = list(MaintenanceLog.select().join(Site).where(
        (Site.client == client)
        & (MaintenanceLog.is_visible_to_client == True)  # noqa: E712
        & (MaintenanceLog.performed_at >= start_date)
        & (MaintenanceLog.performed_at <= end_date)
    ).order_by(MaintenanceLog.performed_at.desc()))

    important_logs = [log for log in logs if log.is_important][:5]

    category_counts = {}
    for log in logs:
        cat = log.category or "その他"
        category_counts[cat] = category_counts.get(cat, 0) + 1

    # レポート期間内に有効な注意事項
    notices = Notice.select().join(Site).where(
        (Site.client == client)
        & (Notice.is_visible_to_client == True)  # noqa: E712
        & ((Notice.start_date.is_null()) | (Notice.start_date <= end_date))
        & ((Notice.end_date.is_null()) | (Notice.end_date >= start_date))
    ).order_by(Notice.created_at.desc())

    sites = list(Site.select().where((Site.client == client) & (Site.is_active == True)))  # noqa: E712

    alerts = []
    for site in sites:
        d_alert = get_alert_level(site.domain_expire_date)
        s_alert = get_alert_level(site.ssl_expire_date)
        if d_alert in ('warning', 'danger'):
            alerts.append({'site': site.name, 'type': 'ドメイン期限', 'date': site.domain_expire_date, 'level': d_alert})
        if s_alert in ('warning', 'danger'):
            alerts.append({'site': site.name, 'type': 'SSL証明書期限', 'date': site.ssl_expire_date, 'level': s_alert})

    return {
        'client': client,
        'logs': logs,
        'important_logs': important_logs,
        'category_counts': category_counts,
        'notices': notices,
        'sites': sites,
        'alerts': alerts,
        'selected_month': month,
        'prev_month': prev_month,
        'next_month': next_month,
        'today': datetime.date.today(),
    }
