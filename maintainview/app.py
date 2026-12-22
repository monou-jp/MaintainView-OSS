"""アプリケーション本体（ルーティングの組み立て・共通処理）。"""
import logging
import os
import urllib.parse

from bottle import (
    TEMPLATE_PATH, Bottle, HTTPError, Jinja2Template, abort, jinja2_template,
    jinja2_view, redirect, request, response, static_file,
)
from peewee import DoesNotExist

from . import __version__, settings
from .models import SharedFile, User, init_db, open_database

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(PACKAGE_DIR, 'static')

# テンプレート設定（自動エスケープを必ず有効にする）
TEMPLATE_PATH.insert(0, os.path.join(PACKAGE_DIR, 'templates'))


def _asset_version():
    """静的ファイルのキャッシュ更新用（バージョン + 最終更新時刻）。"""
    try:
        mtime = max(int(os.path.getmtime(os.path.join(STATIC_DIR, f))) for f in os.listdir(STATIC_DIR))
    except (OSError, ValueError):
        mtime = 0
    return f"{__version__}.{mtime}"


def _configure_templates():
    from .utils import days_until, filesize, format_date, format_datetime, get_alert_level, nl2br, safe_url
    Jinja2Template.settings = {
        'autoescape': True,
        'filters': {'nl2br': nl2br, 'safe_url': safe_url, 'filesize': filesize},
        'globals': {'format_date': format_date, 'format_datetime': format_datetime,
                    'get_alert_level': get_alert_level, 'days_until': days_until,
                    'app_version': __version__, 'asset_version': _asset_version(),
                    'mv_settings': settings},
    }


_configure_templates()

from .auth import (  # noqa: E402
    authenticate, check_csrf_token, generate_csrf_token, get_current_user, hash_password,
    login_required, login_user, logout_user, validate_password,
)
from .routes_admin import admin_app  # noqa: E402
from .routes_client import client_app  # noqa: E402
from .utils import (  # noqa: E402
    get_app_settings, get_display_labels, get_flash, verify_file_token,
)

logger = logging.getLogger('maintainview')

app = Bottle()

# ---------------------------------------------------------------------------
# 共通処理
# ---------------------------------------------------------------------------


def not_found_plugin(callback):
    """存在しないレコードへのアクセスを 500 ではなく 404 にする。"""
    def wrapper(*args, **kwargs):
        try:
            return callback(*args, **kwargs)
        except DoesNotExist:
            abort(404, "指定されたデータが見つかりません。")
    return wrapper


def security_headers():
    response.set_header('X-Content-Type-Options', 'nosniff')
    response.set_header('X-Frame-Options', 'DENY')
    response.set_header('Referrer-Policy', 'same-origin')
    if not request.path.startswith('/static/') and request.path != '/api/version':
        response.set_header('Cache-Control', 'no-store')


def limit_request_size():
    if request.method == 'POST' and (request.content_length or 0) > settings.MAX_UPLOAD_BYTES + 1024 * 1024:
        abort(413, "送信データが大きすぎます。")


for _app in (app, admin_app, client_app):
    _app.install(not_found_plugin)
    _app.add_hook('after_request', security_headers)
    _app.add_hook('before_request', limit_request_size)


def _base_context(**extra):
    ctx = {
        'current_user': get_current_user(),
        'labels': get_display_labels(),
        'csrf_token': generate_csrf_token(),
        'read_only_mode': settings.READ_ONLY_MODE,
        'messages': get_flash(),
    }
    ctx.update(extra)
    return ctx


def admin_exists():
    return User.select().where(User.role == 'admin').exists()

# ---------------------------------------------------------------------------
# ログイン・初期セットアップ
# ---------------------------------------------------------------------------


@app.route('/login', method=['GET', 'POST'])
@jinja2_view('login.html')
def login():
    if not admin_exists():
        redirect('/setup')
    user = get_current_user()
    if user:
        redirect('/admin' if user.role == 'admin' else '/client')

    error = None
    email = ''
    if request.method == 'POST':
        check_csrf_token(allow_read_only=True)
        email = request.forms.getunicode('email', '').strip()
        password = request.forms.getunicode('password', '')
        user, error = authenticate(email, password)
        if user:
            login_user(user)
            redirect('/admin' if user.role == 'admin' else '/client')

    return _base_context(error=error, email=email, demo_accounts=settings.DEMO_ACCOUNTS)


@app.route('/setup', method=['GET', 'POST'])
@jinja2_view('setup.html')
def setup():
    """管理者が1人もいない場合のみ利用できる初期セットアップ画面。"""
    if admin_exists():
        redirect('/login')
    error = None
    email = ''
    if request.method == 'POST':
        check_csrf_token()
        email = request.forms.getunicode('email', '').strip().lower()
        password = request.forms.getunicode('password', '')
        password_confirm = request.forms.getunicode('password_confirm', '')
        if not email or '@' not in email:
            error = "メールアドレスを入力してください。"
        elif password != password_confirm:
            error = "パスワードが一致しません。"
        else:
            error = validate_password(password)
        if not error:
            user = User.create(email=email, password_hash=hash_password(password), role='admin')
            login_user(user)
            redirect('/admin')
    return _base_context(error=error, email=email)


@app.route('/logout', method=['GET', 'POST'])
def logout():
    if request.method == 'POST':
        check_csrf_token(allow_read_only=True)
        logout_user()
        redirect('/login')
    # GET は確認なしにログアウトさせられないよう、ログイン中ならトップへ戻す
    if get_current_user():
        redirect('/')
    redirect('/login')


@app.route('/')
def index():
    user = get_current_user()
    if not user:
        redirect('/login')
    redirect('/admin' if user.role == 'admin' else '/client')

# ---------------------------------------------------------------------------
# ファイル配信（権限チェック付き）
# ---------------------------------------------------------------------------


def _content_disposition(filename):
    ascii_name = filename.encode('ascii', 'ignore').decode('ascii').replace('"', '') or 'download'
    quoted = urllib.parse.quote(filename, safe='')
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quoted}"


@app.route('/files/<token>')
@login_required()
def download_file(token):
    file_id = verify_file_token(token)
    if not file_id:
        abort(404, "ダウンロードURLが無効か、有効期限が切れています。ページを再読み込みしてください。")

    f = SharedFile.get_or_none(SharedFile.id == file_id)
    if f is None or f.is_deleted:
        abort(404, "ファイルが見つかりません。")

    user = get_current_user()
    if user.role != 'admin':
        if not f.client_visible:
            abort(403, "このファイルにアクセスする権限がありません。")
        if f.site is not None:
            if f.site.client_id != user.client_id or not get_app_settings().get('show_files'):
                abort(403, "このファイルにアクセスする権限がありません。")
        elif f.request is not None:
            if f.request.client_id != user.client_id:
                abort(403, "このファイルにアクセスする権限がありません。")
        else:
            abort(403, "このファイルにアクセスする権限がありません。")

    upload_root = os.path.abspath(settings.UPLOAD_DIR)
    res = static_file(f.stored_path, root=upload_root, mimetype='application/octet-stream')
    if isinstance(res, HTTPError):
        logger.error("shared file missing on disk: id=%s path=%s", f.id, f.stored_path)
        abort(404, "ファイルが見つかりません。")
    res.set_header('Content-Disposition', _content_disposition(f.original_filename))
    res.set_header('X-Content-Type-Options', 'nosniff')
    res.set_header('Cache-Control', 'private, no-store')
    return res


@app.route('/static/<filepath:path>')
def static_assets(filepath):
    res = static_file(filepath, root=STATIC_DIR)
    if not isinstance(res, HTTPError):
        res.set_header('Cache-Control', 'public, max-age=604800')
    return res


@app.route('/api/version')
def api_version():
    return {"version": __version__, "system": "MaintainView-OSS", "status": "OK"}

# ---------------------------------------------------------------------------
# エラーページ
# ---------------------------------------------------------------------------


def _render_error(error, template):
    try:
        ctx = {
            'current_user': get_current_user(),
            'read_only_mode': settings.READ_ONLY_MODE,
            'error_message': error.body if isinstance(error.body, str) else '',
            'status_code': error.status_code,
            'labels': get_display_labels(),
            'app_settings': get_app_settings(),
            'csrf_token': generate_csrf_token(),
            'messages': [],
        }
        return jinja2_template(template, ctx)
    except Exception:  # エラーページの描画でさらに失敗した場合
        logger.exception("failed to render error page")
        return f"Error {error.status_code}"


def _error403(error):
    return _render_error(error, 'error_403.html')


def _error_generic(error):
    if error.status_code >= 500:
        if error.exception:
            logger.error("unhandled exception", exc_info=(type(error.exception), error.exception,
                                                          error.exception.__traceback__))
        if settings.DEBUG:
            return app.default_error_handler(error)  # Bottle 標準のトレースバック表示
        error.body = "サーバー内部でエラーが発生しました。"
    return _render_error(error, 'error.html')


for _app in (app, admin_app, client_app):
    _app.error_handler[403] = _error403
    for _code in (400, 404, 405, 413, 500):
        _app.error_handler[_code] = _error_generic

app.mount('/admin', admin_app)
app.mount('/client', client_app)


def set_apps_catchall(value):
    """テスト用: 例外をそのまま送出させる。"""
    for a in (app, admin_app, client_app):
        a.catchall = value

# ---------------------------------------------------------------------------
# 起動
# ---------------------------------------------------------------------------


def setup_logging():
    level = logging.DEBUG if settings.DEBUG else logging.INFO
    logging.basicConfig(level=level, format='%(asctime)s %(levelname)s %(name)s: %(message)s')


def bootstrap():
    """設定読み込み・DB 初期化を行い、WSGI アプリを返す。"""
    settings.load()
    setup_logging()
    db_dir = os.path.dirname(settings.DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    open_database(settings.DB_PATH)
    init_db()
    return app
