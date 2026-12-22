import datetime
import json
import os
import re
import urllib.parse
import uuid

from bottle import request, response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from markupsafe import Markup, escape

from . import settings

# ---------------------------------------------------------------------------
# 日付
# ---------------------------------------------------------------------------


def _to_date(value):
    if not value:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.datetime.strptime(str(value)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def days_until(expire_date):
    expire_date = _to_date(expire_date)
    if expire_date is None:
        return None
    return (expire_date - datetime.date.today()).days


def get_alert_level(expire_date):
    days_left = days_until(expire_date)
    if days_left is None:
        return None
    if days_left <= settings.ALERT_THRESHOLD_DANGER:
        return 'danger'
    if days_left <= settings.ALERT_THRESHOLD_WARNING:
        return 'warning'
    return 'success'


def format_date(date_val):
    if not date_val:
        return ""
    if isinstance(date_val, (datetime.date, datetime.datetime)):
        return date_val.strftime('%Y-%m-%d')
    return date_val


def format_datetime(value):
    if not value:
        return ""
    if isinstance(value, datetime.datetime):
        return value.strftime('%Y-%m-%d %H:%M')
    return format_date(value)


def filesize(num):
    num = num or 0
    for unit in ('B', 'KB', 'MB'):
        if num < 1024 or unit == 'MB':
            return f"{num:.0f} {unit}" if unit == 'B' else f"{num:.1f} {unit}"
        num /= 1024


def _parse_year_month(year_month):
    if year_month and re.fullmatch(r'\d{4}-\d{1,2}', year_month):
        year, month = map(int, year_month.split('-'))
        if 1 <= month <= 12 and 1900 <= year <= 9999:
            return year, month
    today = datetime.date.today()
    return today.year, today.month


def normalize_month(year_month):
    year, month = _parse_year_month(year_month)
    return f"{year:04d}-{month:02d}"


def get_month_range(year_month=None):
    year, month = _parse_year_month(year_month)
    start_date = datetime.date(year, month, 1)
    if month == 12:
        end_date = datetime.date(year + 1, 1, 1) - datetime.timedelta(days=1)
    else:
        end_date = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)
    return start_date, end_date


def get_prev_next_month(year_month):
    year, month = _parse_year_month(year_month)
    current = datetime.date(year, month, 1)
    prev_month = (current - datetime.timedelta(days=1)).strftime('%Y-%m')
    next_date = datetime.date(year + 1, 1, 1) if month == 12 else datetime.date(year, month + 1, 1)
    return prev_month, next_date.strftime('%Y-%m')

# ---------------------------------------------------------------------------
# フォーム入力
# ---------------------------------------------------------------------------


class FormError(Exception):
    """入力値が不正。メッセージは利用者にそのまま表示する。"""


def form_get(name, default=''):
    value = request.forms.getunicode(name)
    if value is None:
        return default
    return value.strip()


def form_bool(name):
    return request.forms.getunicode(name) in ('on', 'true', '1')


def form_required(name, label):
    value = form_get(name)
    if not value:
        raise FormError(f"「{label}」を入力してください。")
    return value


def form_date(name, label, required=False):
    value = form_get(name)
    if not value:
        if required:
            raise FormError(f"「{label}」を入力してください。")
        return None
    parsed = _to_date(value)
    if parsed is None:
        raise FormError(f"「{label}」の日付形式が正しくありません（YYYY-MM-DD）。")
    return parsed


def form_url(name, label):
    value = form_get(name)
    if not value:
        return None
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise FormError(f"「{label}」は http:// または https:// で始まるURLを入力してください。")
    return value


def safe_url(value):
    """テンプレート用: http(s) 以外の URL（javascript: など）はリンクにしない。"""
    if value and urllib.parse.urlparse(value).scheme in ('http', 'https'):
        return value
    return '#'


def nl2br(value):
    """HTML エスケープした上で改行を <br> に変換する。"""
    if not value:
        return ''
    escaped = escape(value)
    return Markup(re.sub(r'\r\n|\r|\n', '<br>\n', str(escaped)))

# ---------------------------------------------------------------------------
# フラッシュメッセージ
# ---------------------------------------------------------------------------


def set_flash(message, category='info'):
    payload = urllib.parse.quote(json.dumps([category, message], ensure_ascii=False))
    response.set_cookie('flash', payload, path='/', max_age=60, httponly=True, samesite='Lax')


def get_flash():
    raw = request.get_cookie('flash')
    if not raw:
        return []
    response.delete_cookie('flash', path='/')
    try:
        category, message = json.loads(urllib.parse.unquote(raw))
    except (ValueError, TypeError):
        return []
    if category not in ('success', 'info', 'warning', 'danger'):
        category = 'info'
    return [(category, str(message))]

# ---------------------------------------------------------------------------
# 表示設定
# ---------------------------------------------------------------------------


def get_display_labels():
    from .models import AppSetting, DisplayLabel

    labels = settings.DEFAULT_LABELS.copy()
    for row in DisplayLabel.select():  # v1.4 以前の設定
        if row.key in labels and row.value:
            labels[row.key] = row.value
    rows = AppSetting.select().where(AppSetting.key.startswith('label_') | AppSetting.key.startswith('status_'))
    for row in rows:
        if row.key in labels and row.value:
            labels[row.key] = row.value
    return labels


def get_app_settings():
    from .models import AppSetting

    config = settings.DEFAULT_SETTINGS.copy()
    for row in AppSetting.select().where(AppSetting.key.startswith('show_')):
        if row.key in config:
            config[row.key] = row.value.lower() == 'true'
    return config

# ---------------------------------------------------------------------------
# ファイル
# ---------------------------------------------------------------------------


def _file_serializer():
    return URLSafeTimedSerializer(settings.SECRET_KEY, salt=settings.FILE_TOKEN_SALT)


def generate_file_token(file_id):
    return _file_serializer().dumps(file_id)


def verify_file_token(token):
    try:
        file_id = _file_serializer().loads(token, max_age=settings.FILE_TOKEN_MAX_AGE)
    except BadSignature:
        return None
    return file_id if isinstance(file_id, int) else None


def upload_original_name(upload):
    """アップロードされたファイルの元の名前（日本語を保持し、パス部分・制御文字を除去）。"""
    raw = upload.raw_filename or ''
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8', 'replace')
    raw = raw.replace('\\', '/').split('/')[-1]
    raw = re.sub(r'[\x00-\x1f\x7f"<>|:*?]', '', raw).strip(' .')
    return raw[:200]


def has_upload(upload):
    return bool(upload is not None and getattr(upload, 'raw_filename', None) and upload_original_name(upload))


def validate_upload(upload):
    """問題があればエラーメッセージを返す。"""
    if not has_upload(upload):
        return "ファイルが選択されていません。"
    ext = os.path.splitext(upload_original_name(upload))[1].lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        return f"許可されていないファイル形式です: {ext or '(拡張子なし)'}"
    upload.file.seek(0, 2)
    size = upload.file.tell()
    upload.file.seek(0)
    if size > settings.MAX_UPLOAD_BYTES:
        return f"ファイルサイズが大きすぎます（最大 {settings.MAX_UPLOAD_BYTES // 1024 // 1024}MB）。"
    return None


def save_uploaded_file(upload, user, site=None, request_obj=None, title=None, description=None,
                       category=None, client_visible=True):
    """ファイルを保存して SharedFile を返す。戻り値: (SharedFile or None, エラーメッセージ or None)"""
    from .models import SharedFile

    error = validate_upload(upload)
    if error:
        return None, error

    original_name = upload_original_name(upload)
    ext = os.path.splitext(original_name)[1].lower()
    upload.file.seek(0, 2)
    size = upload.file.tell()
    upload.file.seek(0)

    # 保存名はランダムにし、元のファイル名はDBにのみ保持する
    stored_name = uuid.uuid4().hex + ext
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    save_path = os.path.join(settings.UPLOAD_DIR, stored_name)
    upload.save(save_path)

    shared_file = SharedFile.create(
        site=site,
        request=request_obj,
        uploaded_by=user,
        title=title or original_name,
        description=description,
        category=category,
        original_filename=original_name,
        stored_path=stored_name,
        size_bytes=size,
        content_type=upload.content_type,
        client_visible=client_visible,
    )
    return shared_file, None
