"""v1.6 で修正・追加した機能のテスト。"""
from maintainview.auth import verify_password
from maintainview.models import AppSetting, MaintenanceLog, Notice, Request, SharedFile, Site, User
from maintainview.utils import generate_file_token, get_display_labels


def test_admin_can_manage_client_user_status_and_password(admin_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email='c@test.com', client=client)
    res = admin_client.post_with_csrf(f'/admin/clients/{client.id}/users', {
        'action': 'update_status', 'user_id': user.id})
    assert res.status_code == 302
    assert User.get_by_id(user.id).is_active is False

    admin_client.post_with_csrf(f'/admin/clients/{client.id}/users', {
        'action': 'change_password', 'user_id': user.id, 'new_password': 'new-password-123'})
    assert verify_password('new-password-123', User.get_by_id(user.id).password_hash)


def test_duplicate_user_email_is_rejected(admin_client, client_factory, client_user_factory):
    client = client_factory()
    client_user_factory(email='dup@test.com', client=client)
    res = admin_client.post_with_csrf(f'/admin/clients/{client.id}/users/new', {
        'email': 'DUP@test.com', 'password': 'password123'})
    assert res.status_code == 302
    assert User.select().where(User.email.contains('dup')).count() == 1


def test_log_and_notice_delete(admin_client, client_factory):
    site = Site.create(client=client_factory(), name='S')
    log = MaintenanceLog.create(site=site, performed_at='2026-01-01', category='c', summary='s')
    notice = Notice.create(site=site, title='t', body='b')
    admin_client.post_with_csrf(f'/admin/logs/{log.id}/delete')
    admin_client.post_with_csrf(f'/admin/notices/{notice.id}/delete')
    assert not MaintenanceLog.select().exists()
    assert not Notice.select().exists()


def test_invalid_date_is_rejected(admin_client, client_factory):
    site = Site.create(client=client_factory(), name='S')
    admin_client.post_with_csrf(f'/admin/sites/{site.id}/logs/new', {
        'performed_at': 'not-a-date', 'category': 'c', 'summary': 's'})
    assert not MaintenanceLog.select().exists()


def test_label_reset_to_default_when_blank(admin_client):
    admin_client.post_with_csrf('/admin/settings', {'label_log': 'Custom'})
    assert get_display_labels()['label_log'] == 'Custom'
    admin_client.post_with_csrf('/admin/settings', {'label_log': ''})
    assert get_display_labels()['label_log'] == '保守ログ'
    assert not AppSetting.filter(key='label_log').exists()


def test_admin_password_change_requires_current_password(admin_client, admin_user):
    admin_client.post_with_csrf('/admin/settings', {
        'action': 'change_password', 'current_password': 'wrong',
        'new_password': 'new-password-1', 'new_password_confirm': 'new-password-1'})
    assert verify_password('password', User.get_by_id(admin_user.id).password_hash)
    admin_client.post_with_csrf('/admin/settings', {
        'action': 'change_password', 'current_password': 'password',
        'new_password': 'new-password-1', 'new_password_confirm': 'new-password-1'})
    assert verify_password('new-password-1', User.get_by_id(admin_user.id).password_hash)
    admin_client.app.get('/admin/', status=200)  # 自分のセッションは維持される


def test_add_admin(admin_client):
    admin_client.post_with_csrf('/admin/settings', {
        'action': 'add_admin', 'email': 'second@test.com', 'password': 'password123'})
    assert User.get(User.email == 'second@test.com').role == 'admin'


def test_client_account_password_change(auth_client, client_factory, client_user_factory):
    user = client_user_factory(email='c@test.com', client=client_factory())
    auth_client.login(user.email)
    auth_client.app.get('/client/account')
    auth_client.post_with_csrf('/client/account', {
        'current_password': 'password', 'new_password': 'client-new-pass', 'new_password_confirm': 'client-new-pass'})
    assert verify_password('client-new-pass', User.get_by_id(user.id).password_hash)


def test_japanese_filename_upload_and_download(admin_client, client_factory, client_user_factory, auth_client):
    client = client_factory()
    site = Site.create(client=client, name='S')
    res = admin_client.post_with_csrf(
        f'/admin/sites/{site.id}/files',
        {'title': '', 'client_visible': 'on'},
        upload_files=[('file', '請求書.pdf', b'%PDF-1.4 test')],
    )
    assert res.status_code == 302
    f = SharedFile.get()
    assert f.original_filename == '請求書.pdf'
    assert '/' not in f.stored_path and f.stored_path.endswith('.pdf')

    res = admin_client.app.get(f'/files/{generate_file_token(f.id)}')
    assert res.body == b'%PDF-1.4 test'
    assert "filename*=UTF-8''%E8%AB%8B%E6%B1%82%E6%9B%B8.pdf" in res.headers['Content-Disposition']


def test_disallowed_extension_rejected(admin_client, client_factory):
    site = Site.create(client=client_factory(), name='S')
    admin_client.post_with_csrf(f'/admin/sites/{site.id}/files', {},
                                upload_files=[('file', 'evil.html', b'<script>')])
    assert not SharedFile.select().exists()


def test_client_request_with_bad_attachment_shows_error(auth_client, client_factory, client_user_factory):
    user = client_user_factory(email='c@test.com', client=client_factory())
    auth_client.login(user.email)
    auth_client.app.get('/client/requests/new')
    res = auth_client.post_with_csrf('/client/requests/new', {'site_id': 'all', 'subject': 'S', 'body': 'B'},
                                     upload_files=[('file', 'x.exe', b'MZ')])
    assert res.status_code == 200
    assert '許可されていない' in res.text
    assert not Request.select().exists()


def test_requests_feature_disabled_blocks_detail(auth_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email='c@test.com', client=client)
    req = Request.create(client=client, subject='s', body='b', created_by=user)
    AppSetting.create(key='show_requests', value='false')
    auth_client.login(user.email)
    auth_client.app.get(f'/client/requests/{req.id}', status=404)


def test_request_to_log_without_site(admin_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email='c@test.com', client=client)
    req = Request.create(client=client, subject='s', body='b', created_by=user)
    res = admin_client.app.get(f'/admin/requests/{req.id}/create_log')
    assert res.status_code == 302


def test_api_version(test_app):
    from maintainview import __version__
    assert test_app.get('/api/version').json['version'] == __version__
