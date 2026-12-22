"""セキュリティ関連の回帰テスト。"""
import datetime

from maintainview import settings
from maintainview.auth import hash_password, verify_password
from maintainview.models import LoginAttempt, Request, SharedFile, Site, User
from maintainview.utils import generate_file_token


def test_template_autoescape_prevents_xss(auth_client, client_factory, client_user_factory, admin_user):
    """クライアントが投稿したスクリプトが管理画面でエスケープされること"""
    client = client_factory()
    user = client_user_factory(email="c@test.com", client=client)
    req = Request.create(client=client, subject='<script>alert(1)</script>', body='<img src=x onerror=alert(2)>',
                         created_by=user)
    auth_client.login(admin_user.email, 'password')
    res = auth_client.app.get(f'/admin/requests/{req.id}')
    assert '<script>alert(1)</script>' not in res.text
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in res.text
    assert '<img src=x' not in res.text


def test_nl2br_escapes_log_details(auth_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email="c@test.com", client=client)
    site = Site.create(client=client, name="S")
    from maintainview.models import MaintenanceLog
    MaintenanceLog.create(site=site, performed_at=datetime.date.today(), category='c', summary='s',
                          details='line1\n<script>x</script>')
    auth_client.login(user.email)
    res = auth_client.app.get('/client/')
    assert 'line1<br>' in res.text
    assert '<script>x</script>' not in res.text


def test_javascript_url_rejected(admin_client, client_factory):
    client = client_factory()
    res = admin_client.post_with_csrf('/admin/sites/new', {
        'client_id': client.id, 'name': 'Evil', 'url': 'javascript:alert(1)'})
    assert res.status_code == 302
    assert not Site.filter(name='Evil').exists()


def test_session_cookie_is_not_pickle_and_tamper_proof(auth_client, admin_user):
    auth_client.login(admin_user.email)
    cookie = auth_client.app.cookies['mv_session']
    assert not cookie.startswith('!')  # Bottle の pickle 署名 Cookie ではない
    auth_client.app.set_cookie('mv_session', cookie[:-2] + 'xx')
    res = auth_client.app.get('/admin/', status=302)
    assert res.headers['Location'].endswith('/login')


def test_password_change_invalidates_other_sessions(auth_client, admin_user):
    auth_client.login(admin_user.email)
    admin_user.password_hash = hash_password('another-password')
    admin_user.save()
    auth_client.app.get('/admin/', status=302)


def test_client_cannot_access_admin(auth_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email="c@test.com", client=client)
    auth_client.login(user.email)
    auth_client.app.get('/admin/', status=403)


def test_inactive_client_company_blocks_login(auth_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email="c@test.com", client=client)
    client.is_active = False
    client.save()
    res = auth_client.login(user.email)
    assert res.status_code == 200
    assert 'メールアドレスまたはパスワードが正しくありません' in res.text


def test_login_rate_limit(auth_client, admin_user):
    for _ in range(settings.LOGIN_MAX_FAILURES):
        auth_client.login(admin_user.email, 'wrong')
    res = auth_client.login(admin_user.email, 'password')
    assert res.status_code == 200
    assert '上限' in res.text
    LoginAttempt.delete().execute()
    res = auth_client.login(admin_user.email, 'password')
    assert res.status_code == 302


def test_login_is_case_insensitive(auth_client, admin_user):
    res = auth_client.login(admin_user.email.upper())
    assert res.status_code == 302


def test_legacy_password_hash_is_accepted_and_upgraded(auth_client, admin_user):
    import hashlib
    salt = 'abcd'
    legacy = f"{salt}${hashlib.pbkdf2_hmac('sha256', b'password', salt.encode(), 100000).hex()}"
    assert verify_password('password', legacy)
    admin_user.password_hash = legacy
    admin_user.save()
    assert auth_client.login(admin_user.email).status_code == 302
    assert User.get_by_id(admin_user.id).password_hash.startswith('pbkdf2_sha256$')


def test_security_headers(test_app, admin_user):
    res = test_app.get('/login')
    assert res.headers['X-Content-Type-Options'] == 'nosniff'
    assert res.headers['X-Frame-Options'] == 'DENY'


def test_missing_record_returns_404(admin_client):
    admin_client.app.get('/admin/clients/9999', status=404)
    admin_client.app.get('/admin/sites/9999/logs', status=404)


def test_invalid_month_param_does_not_crash(auth_client, client_factory, client_user_factory):
    client = client_factory()
    user = client_user_factory(email="c@test.com", client=client)
    auth_client.login(user.email)
    auth_client.app.get('/client/logs?month=abc')
    auth_client.app.get('/client/reports/monthly?month=2026-13')


def test_logout_requires_post(auth_client, admin_user):
    auth_client.login(admin_user.email)
    auth_client.app.get('/logout', status=302)
    auth_client.app.get('/admin/', status=200)  # GET ではログアウトされない


def _make_file(client, site=None, request=None, uploader=None, **kw):
    return SharedFile.create(site=site, request=request, uploaded_by=uploader, title='f', original_filename='f.txt',
                             stored_path='nonexistent.txt', size_bytes=1, **kw)


def test_file_download_authorization(auth_client, client_factory, client_user_factory, admin_user):
    c1, c2 = client_factory('A'), client_factory('B')
    u1 = client_user_factory(email='a@test.com', client=c1)
    s2 = Site.create(client=c2, name='other')
    other_file = _make_file(c2, site=s2, uploader=admin_user)
    hidden_file = _make_file(c1, site=Site.create(client=c1, name='own'), uploader=admin_user, client_visible=False)
    auth_client.login(u1.email)
    auth_client.app.get(f'/files/{generate_file_token(other_file.id)}', status=403)
    auth_client.app.get(f'/files/{generate_file_token(hidden_file.id)}', status=403)
    auth_client.app.get('/files/invalid-token', status=404)


def test_setup_only_when_no_admin(test_app):
    res = test_app.get('/login', status=302)
    assert res.headers['Location'].endswith('/setup')
    res = test_app.get('/setup')
    form = res.forms[0]
    form['email'] = 'first@example.com'
    form['password'] = 'longpassword'
    form['password_confirm'] = 'longpassword'
    res = form.submit()
    assert res.status_code == 302
    assert User.get(User.email == 'first@example.com').role == 'admin'
    # 管理者作成後は使えない
    res = test_app.get('/setup', status=302)


def test_weak_password_rejected_on_setup(test_app):
    res = test_app.get('/setup')
    form = res.forms[0]
    form['email'] = 'first@example.com'
    form['password'] = 'short'
    form['password_confirm'] = 'short'
    res = form.submit()
    assert res.status_code == 200
    assert not User.select().exists()
