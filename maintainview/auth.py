"""認証・セッション・CSRF。

セッションは itsdangerous で署名した JSON を Cookie に保存します
（Bottle 標準の署名付き Cookie は pickle を使うため使用しません）。
"""
import datetime
import functools
import hashlib
import hmac
import logging
import os
import secrets

from bottle import abort, redirect, request, response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from peewee import fn

from . import settings
from .models import LoginAttempt, User

logger = logging.getLogger('maintainview')

SESSION_COOKIE = 'mv_session'
PBKDF2_ITERATIONS = 310000
_LEGACY_ITERATIONS = 100000

# ---------------------------------------------------------------------------
# パスワード
# ---------------------------------------------------------------------------


def hash_password(password, salt=None, iterations=PBKDF2_ITERATIONS):
    """PBKDF2-SHA256 でハッシュ化する。形式: pbkdf2_sha256$<回数>$<salt>$<hash>"""
    if salt is None:
        salt = os.urandom(16).hex()
    pwd_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${pwd_hash}"


def verify_password(password, stored_password):
    if not password or not stored_password:
        return False
    try:
        parts = stored_password.split('$')
        if len(parts) == 4:
            _, iterations, salt, pwd_hash = parts
            iterations = int(iterations)
        elif len(parts) == 2:  # v1.5 以前の形式
            salt, pwd_hash = parts
            iterations = _LEGACY_ITERATIONS
        else:
            return False
        new_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), iterations).hex()
        return hmac.compare_digest(new_hash, pwd_hash)
    except (ValueError, TypeError):
        return False


def needs_rehash(stored_password):
    return not stored_password.startswith(f"pbkdf2_sha256${PBKDF2_ITERATIONS}$")


def validate_password(password):
    """問題があればエラーメッセージ、なければ None を返す。"""
    if not password or len(password) < settings.PASSWORD_MIN_LENGTH:
        return f"パスワードは{settings.PASSWORD_MIN_LENGTH}文字以上で入力してください。"
    return None


def _password_fingerprint(user):
    """パスワード変更で既存セッションを無効化するための値。"""
    return hmac.new(settings.SECRET_KEY.encode(), user.password_hash.encode(), 'sha256').hexdigest()[:16]

# ---------------------------------------------------------------------------
# セッション
# ---------------------------------------------------------------------------


def _serializer():
    return URLSafeTimedSerializer(settings.SECRET_KEY, salt='maintainview-session')


def _is_https():
    if settings.SESSION_COOKIE_SECURE is not None:
        return bool(settings.SESSION_COOKIE_SECURE)
    if request.environ.get('wsgi.url_scheme') == 'https' or request.environ.get('HTTPS', '').lower() in ('on', '1'):
        return True
    if settings.TRUST_PROXY_HEADERS:
        return request.environ.get('HTTP_X_FORWARDED_PROTO', '').lower() == 'https'
    return False


def get_session():
    cached = request.environ.get('maintainview.session')
    if cached is not None:
        return cached
    data = {}
    raw = request.get_cookie(SESSION_COOKIE)
    if raw:
        try:
            loaded = _serializer().loads(raw, max_age=settings.SESSION_LIFETIME)
            if isinstance(loaded, dict):
                data = loaded
        except BadSignature:  # 改ざん・期限切れ（SignatureExpired も含む）
            data = {}
    request.environ['maintainview.session'] = data
    return data


def set_session(data):
    request.environ['maintainview.session'] = data
    request.environ.pop('maintainview.user', None)
    if not data:
        response.delete_cookie(SESSION_COOKIE, path='/')
        return
    response.set_cookie(
        SESSION_COOKIE, _serializer().dumps(data), path='/',
        httponly=True, samesite='Lax', secure=_is_https(),
    )


def login_user(user):
    """ログイン状態にする。セッション固定化対策として CSRF トークンも新しくする。"""
    set_session({
        'user_id': user.id,
        'pv': _password_fingerprint(user),
        'csrf_token': secrets.token_hex(32),
    })


def logout_user():
    set_session({})


def get_current_user():
    env = request.environ
    if 'maintainview.user' in env:
        return env['maintainview.user']
    user = None
    session = get_session()
    user_id = session.get('user_id')
    if user_id:
        user = User.get_or_none(User.id == user_id)
        if user is not None and (not user.can_login
                                 or not hmac.compare_digest(session.get('pv', ''), _password_fingerprint(user))):
            user = None
    env['maintainview.user'] = user
    return user


def login_required(role=None):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                redirect('/login')
            if role and user.role != role:
                abort(403, "この画面にアクセスする権限がありません。")
            return func(*args, **kwargs)
        return wrapper
    return decorator

# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------


def generate_csrf_token():
    session = get_session()
    if 'csrf_token' not in session:
        session = dict(session, csrf_token=secrets.token_hex(32))
        set_session(session)
    return session['csrf_token']


def check_csrf_token(allow_read_only=False):
    """POST リクエストの CSRF トークンを検証する。読み取り専用モード中は書き込みも拒否する。"""
    token = request.forms.get('csrf_token') or request.headers.get('X-CSRF-Token') or ''
    expected = get_session().get('csrf_token') or ''
    if not token or not expected or not hmac.compare_digest(token, expected):
        abort(403, "CSRF token missing or invalid.")
    if settings.READ_ONLY_MODE and not allow_read_only:
        abort(403, "Read-only mode is enabled. Changes are not allowed.")

# ---------------------------------------------------------------------------
# ログイン試行制限
# ---------------------------------------------------------------------------


def client_ip():
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.environ.get('HTTP_X_FORWARDED_FOR', '')
        if forwarded:
            return forwarded.split(',')[0].strip()
    return request.environ.get('REMOTE_ADDR')


def is_login_locked(email, ip):
    since = datetime.datetime.now() - datetime.timedelta(seconds=settings.LOGIN_WINDOW)
    failures = LoginAttempt.select().where(
        (LoginAttempt.created_at >= since) & (LoginAttempt.success == False)  # noqa: E712
    )
    if failures.where(LoginAttempt.email == email).count() >= settings.LOGIN_MAX_FAILURES:
        return True
    if ip and failures.where(LoginAttempt.ip_address == ip).count() >= settings.LOGIN_MAX_FAILURES_PER_IP:
        return True
    return False


def record_login_attempt(email, ip, success):
    try:
        LoginAttempt.create(email=email, ip_address=ip, success=success)
        if success:
            # 成功したらそのメールアドレスの失敗履歴をリセット
            LoginAttempt.delete().where((LoginAttempt.email == email) & (LoginAttempt.success == False)).execute()  # noqa: E712
        cutoff = datetime.datetime.now() - datetime.timedelta(days=1)
        LoginAttempt.delete().where(LoginAttempt.created_at < cutoff).execute()
    except Exception:  # 記録の失敗でログイン処理を止めない
        logger.exception("failed to record login attempt")


def find_user_by_email(email):
    email = (email or '').strip().lower()
    return User.get_or_none(fn.LOWER(User.email) == email)


def authenticate(email, password):
    """認証に成功したら User、失敗したら (None, エラーメッセージ) を返す。"""
    email = (email or '').strip().lower()
    ip = client_ip()
    if is_login_locked(email, ip):
        logger.warning("login locked: email=%s ip=%s", email, ip)
        return None, "ログイン試行回数が上限に達しました。しばらく時間をおいてから再度お試しください。"
    user = find_user_by_email(email)
    if user is None:
        # ユーザーの有無で応答時間が変わらないようにダミー計算を行う
        verify_password(password or '', hash_password('dummy-password'))
        ok = False
    else:
        ok = verify_password(password or '', user.password_hash) and user.can_login
    record_login_attempt(email, ip, ok)
    if not ok:
        logger.info("login failed: email=%s ip=%s", email, ip)
        return None, "メールアドレスまたはパスワードが正しくありません。"
    if not settings.READ_ONLY_MODE:
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = datetime.datetime.now()
        user.save()
    return user, None
