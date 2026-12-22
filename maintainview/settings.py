"""MaintainView の設定。

設定値は次の優先順位で決まります（下ほど優先）。

1. このファイルに書かれた既定値
2. プロジェクト直下の ``local_settings.py``（``local_settings.example.py`` をコピーして作成）
3. 環境変数 ``MAINTAINVIEW_<設定名>``（例: ``MAINTAINVIEW_SECRET_KEY``）

このファイル自体は編集せず、``local_settings.py`` か環境変数で上書きしてください。
"""
import importlib.util
import os
import secrets
import sys

# プロジェクトのルートディレクトリ（index.py / manage.py がある場所）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------------------
# 基本設定
# ---------------------------------------------------------------------------

# セッション・ファイルURLの署名鍵。空の場合は DATA_DIR/secret_key を自動生成して使用します。
SECRET_KEY = ''

# データ保存先（DB・アップロードファイル・自動生成した鍵）。Webから直接参照できない場所を推奨。
DATA_DIR = os.path.join(BASE_DIR, 'data')

# SQLite ファイルのパス。空の場合は DATA_DIR/maintenance.db
DB_PATH = ''

# アップロードファイルの保存先。空の場合は DATA_DIR/uploads
UPLOAD_DIR = ''

# True にすると例外時にトレースバックを表示します。本番環境では必ず False にしてください。
DEBUG = False

# デモ用の読み取り専用モード（True: 書き込み禁止）
READ_ONLY_MODE = False

# 読み取り専用モードのログイン画面に表示するデモアカウント
# 読み取り専用モードの案内帯に表示する「システム詳細」のリンク先（空にすると非表示）
DEMO_INFO_URL = 'https://monou.jp'

DEMO_ACCOUNTS = [
    ('管理者', 'admin@example.com', 'admin123'),
    ('クライアント', 'client@example.com', 'client123'),
]

# ---------------------------------------------------------------------------
# セキュリティ
# ---------------------------------------------------------------------------

# ログインセッションの有効期間（秒）
SESSION_LIFETIME = 60 * 60 * 24 * 7

# Cookie に Secure 属性を付けるか。None の場合は HTTPS アクセス時のみ自動で付与します。
SESSION_COOKIE_SECURE = None

# パスワードの最小文字数
PASSWORD_MIN_LENGTH = 8

# ログイン試行制限: 同一メールアドレスで LOGIN_WINDOW 秒以内に LOGIN_MAX_FAILURES 回失敗するとロック
LOGIN_MAX_FAILURES = 5
LOGIN_MAX_FAILURES_PER_IP = 20
LOGIN_WINDOW = 15 * 60

# リバースプロキシ配下で X-Forwarded-For を信頼する場合のみ True
TRUST_PROXY_HEADERS = False

# ファイルダウンロードURLの有効期間（秒）
FILE_TOKEN_MAX_AGE = 60 * 60 * 12

# ---------------------------------------------------------------------------
# 表示・業務設定
# ---------------------------------------------------------------------------

# アラート閾値（日数）
ALERT_THRESHOLD_WARNING = 30  # 注意
ALERT_THRESHOLD_DANGER = 7    # 警告

# 表示ラベル初期値（管理画面のシステム設定から上書き可能）
DEFAULT_LABELS = {
    'label_portal_name': '保守ポータル',
    'label_log': '保守ログ',
    'label_report': '作業報告',
    'label_next_plan': '次回予定',
    'label_caution': '注意事項',
    'label_contract_info': '契約情報',
    'label_renewal_date': '更新予定日',
    'label_domain_expire': 'ドメイン期限',
    'label_ssl_expire': '安全証明書の期限（SSL）',
    'label_monthly_report': '月次レポート',
    'label_request': '依頼',
    'label_files': '資料・ファイル',
    'status_new': '受付済み',
    'status_in_progress': '対応中',
    'status_done': '完了',
}

# 表示項目設定（True: 表示, False: 非表示）
DEFAULT_SETTINGS = {
    'show_contract_info': True,
    'show_renewal_date': True,
    'show_domain_expire': True,
    'show_ssl_expire': True,
    'show_notice': True,
    'show_maintenance_log': True,
    'show_monthly_report': True,
    'show_requests': True,
    'show_files': True,
    'show_top_cards': True,
}

# アップロード設定
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg', '.gif', '.txt', '.csv', '.xlsx', '.docx', '.pptx', '.zip'}
FILE_TOKEN_SALT = 'maintainview-file'

# 既知の安全でない鍵（過去バージョンの既定値）
_INSECURE_KEYS = {'change_strong_strings', 'changeme', 'secret'}

# ---------------------------------------------------------------------------
# 上書きの読み込み
# ---------------------------------------------------------------------------


def _load_local_settings():
    path = os.environ.get('MAINTAINVIEW_SETTINGS') or os.path.join(BASE_DIR, 'local_settings.py')
    if not os.path.exists(path):
        return
    spec = importlib.util.spec_from_file_location('maintainview_local_settings', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    current = sys.modules[__name__]
    for key in dir(module):
        if key.isupper():
            setattr(current, key, getattr(module, key))


def _coerce(value, default):
    if isinstance(default, bool) or default is None and value.lower() in ('true', 'false', '1', '0', 'yes', 'no', 'on', 'off'):
        return value.lower() in ('1', 'true', 'yes', 'on')
    if isinstance(default, int):
        return int(value)
    return value


def _load_env():
    current = sys.modules[__name__]
    prefix = 'MAINTAINVIEW_'
    for env_key, value in os.environ.items():
        if not env_key.startswith(prefix):
            continue
        key = env_key[len(prefix):]
        if key.isupper() and hasattr(current, key) and not key.startswith('_'):
            default = getattr(current, key)
            if isinstance(default, (dict, list, set, tuple)):
                continue
            setattr(current, key, _coerce(value, default))
    # 旧バージョン互換
    if os.environ.get('SECRET_KEY') and not os.environ.get(prefix + 'SECRET_KEY'):
        current.SECRET_KEY = os.environ['SECRET_KEY']


def _ensure_secret_key():
    """SECRET_KEY が未設定なら DATA_DIR/secret_key から読み込み、なければ生成する。"""
    global SECRET_KEY
    if SECRET_KEY:
        if SECRET_KEY in _INSECURE_KEYS or len(SECRET_KEY) < 16:
            raise RuntimeError(
                'SECRET_KEY が安全ではありません。16文字以上のランダムな文字列を設定するか、'
                '空にして自動生成させてください。'
            )
        return
    key_path = os.path.join(DATA_DIR, 'secret_key')
    if os.path.exists(key_path):
        with open(key_path, encoding='utf-8') as f:
            SECRET_KEY = f.read().strip()
        if SECRET_KEY:
            return
    os.makedirs(DATA_DIR, exist_ok=True)
    SECRET_KEY = secrets.token_urlsafe(48)
    fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(SECRET_KEY)


def _resolve_paths():
    global DB_PATH, UPLOAD_DIR
    if not DB_PATH:
        legacy = os.path.join(BASE_DIR, 'maintenance.db')
        DB_PATH = legacy if os.path.exists(legacy) else os.path.join(DATA_DIR, 'maintenance.db')
    if not UPLOAD_DIR:
        UPLOAD_DIR = os.path.join(DATA_DIR, 'uploads')
    if not os.path.isabs(DB_PATH) and DB_PATH != ':memory:':
        DB_PATH = os.path.join(BASE_DIR, DB_PATH)
    if not os.path.isabs(UPLOAD_DIR):
        UPLOAD_DIR = os.path.join(BASE_DIR, UPLOAD_DIR)


def load():
    """設定を読み込む。アプリ起動時（index.py / manage.py）に一度だけ呼ばれる。"""
    global DB_PATH, UPLOAD_DIR
    DB_PATH = UPLOAD_DIR = ''  # import 時に仮決定した値をリセットし、DATA_DIR の上書きを反映させる
    _load_local_settings()
    _load_env()
    _resolve_paths()
    _ensure_secret_key()


_resolve_paths()
