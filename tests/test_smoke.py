"""サンプルデータを投入し、全画面がエラーなく表示されることを確認する。"""
import pytest

from maintainview.models import Client, LogTemplate, MaintenanceLog, Notice, Request, Site
from maintainview.seed import DEMO_ADMIN, DEMO_CLIENT, seed_data


@pytest.fixture
def seeded(test_db, capsys):
    seed_data()


def test_all_admin_pages_render(seeded, auth_client):
    auth_client.login(*DEMO_ADMIN)
    c = Client.get(Client.name == '株式会社サンプル')
    site = Site.select().first()
    req = Request.select().first()
    urls = [
        '/admin/', '/admin/clients', '/admin/clients/new', f'/admin/clients/{c.id}', f'/admin/clients/{c.id}/edit',
        f'/admin/clients/{c.id}/users', '/admin/sites', '/admin/sites/new', f'/admin/sites/new?client_id={c.id}',
        f'/admin/sites/{site.id}', f'/admin/sites/{site.id}/edit', f'/admin/sites/{site.id}/logs',
        '/admin/logs', '/admin/logs?month=2026-01&q=x', '/admin/logs/new', f'/admin/logs/new?site_id={site.id}',
        f'/admin/sites/{site.id}/logs/new', f'/admin/logs/{MaintenanceLog.select().first().id}/edit',
        f'/admin/sites/{site.id}/notices', f'/admin/sites/{site.id}/notices/new',
        f'/admin/notices/{Notice.select().first().id}/edit', f'/admin/sites/{site.id}/files',
        '/admin/log_templates', '/admin/log_templates/new', f'/admin/log_templates/{LogTemplate.select().first().id}',
        f'/admin/reports/monthly/{c.id}', f'/admin/reports/monthly/{c.id}/print', '/admin/settings',
        '/admin/requests', '/admin/requests?status=new', f'/admin/requests/{req.id}',
        f'/admin/requests/{req.id}/create_log',
    ]
    for url in urls:
        res = auth_client.app.get(url)
        assert res.status_code == 200, url


def test_all_client_pages_render(seeded, auth_client):
    auth_client.login(*DEMO_CLIENT)
    site = Site.select().join(Client).where(Client.name == '株式会社サンプル').first()
    req = Request.select().first()
    urls = [
        '/client/', '/client/sites', f'/client/sites/{site.id}', f'/client/sites/{site.id}/files',
        f'/client/sites/{site.id}/logs', '/client/logs', '/client/reports/monthly', '/client/reports/monthly/print',
        '/client/requests', '/client/requests/new', f'/client/requests/new?site_id={site.id}',
        f'/client/requests/{req.id}', '/client/account',
    ]
    for url in urls:
        res = auth_client.app.get(url)
        assert res.status_code == 200, url


def test_error_pages_render(test_app):
    res = test_app.get('/no-such-page', status=404)
    assert '見つかりません' in res.text
