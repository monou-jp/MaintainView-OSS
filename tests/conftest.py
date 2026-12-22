import os
import sys

import pytest
from webtest import TestApp

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from maintainview import settings  # noqa: E402
from maintainview.app import app, set_apps_catchall  # noqa: E402
from maintainview.auth import hash_password  # noqa: E402
from maintainview.models import ALL_MODELS, Client, User, init_db, open_database  # noqa: E402


@pytest.fixture(scope='session', autouse=True)
def test_settings(tmp_path_factory):
    settings.SECRET_KEY = 'test-secret-key-for-maintainview-tests'
    settings.READ_ONLY_MODE = False
    settings.DEBUG = False
    settings.UPLOAD_DIR = str(tmp_path_factory.mktemp('uploads'))
    yield


@pytest.fixture(scope='session')
def test_db(test_settings):
    database = open_database(':memory:')
    init_db()
    yield database
    database.close()


@pytest.fixture(autouse=True)
def clean_db(test_db):
    for model in reversed(ALL_MODELS):
        model.delete().execute()
    settings.READ_ONLY_MODE = False
    yield
    settings.READ_ONLY_MODE = False


@pytest.fixture
def test_app():
    set_apps_catchall(False)
    return TestApp(app)


@pytest.fixture
def admin_user(test_db):
    return User.create(email='admin@test.com', password_hash=hash_password('password'), role='admin')


@pytest.fixture
def client_factory(test_db):
    def _create_client(name="Test Client"):
        return Client.create(name=name, display_name=name)
    return _create_client


@pytest.fixture
def client_user_factory(test_db, admin_user):
    # 管理者が1人もいないと /login は初期セットアップ画面へリダイレクトされるため admin_user に依存させる
    def _create_client_user(email, client, password='password'):
        return User.create(email=email, password_hash=hash_password(password), role='client', client=client)
    return _create_client_user


def _csrf_from(res):
    try:
        tag = res.html.find('input', {'name': 'csrf_token'})
        return tag['value'] if tag else None
    except Exception:
        return None


class AuthClient:
    """ログイン状態を保持し、CSRF トークン付きで POST するテスト用ヘルパー。"""

    def __init__(self, test_app):
        self.app = test_app
        self.csrf_token = None

    def login(self, email, password='password'):
        res = self.app.get('/login')
        form = res.forms[0]
        form['email'] = email
        form['password'] = password
        res = form.submit()
        self.refresh_token()
        return res

    def refresh_token(self, url='/login'):
        res = self.app.get(url, expect_errors=True)
        if res.status_code == 302:
            res = res.follow(expect_errors=True)
        token = _csrf_from(res)
        if token:
            self.csrf_token = token
        return res

    def get_with_csrf(self, url, **kwargs):
        res = self.app.get(url, **kwargs)
        token = _csrf_from(res)
        if token:
            self.csrf_token = token
        return res

    def post_with_csrf(self, url, params=None, upload_files=None, **kwargs):
        if not self.csrf_token:
            self.refresh_token()
        params = dict(params or {})
        params['csrf_token'] = self.csrf_token
        return self.app.post(url, params, upload_files=upload_files, **kwargs)


@pytest.fixture
def auth_client(test_app):
    return AuthClient(test_app)


@pytest.fixture
def admin_client(auth_client, admin_user):
    auth_client.login(admin_user.email, 'password')
    return auth_client
