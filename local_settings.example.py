"""MaintainView のローカル設定サンプル。

このファイルを local_settings.py という名前でコピーし、必要な項目だけ変更してください。
local_settings.py は Git 管理対象外です。
同じ設定は環境変数 MAINTAINVIEW_<設定名>（例: MAINTAINVIEW_DEBUG=true）でも指定できます。
"""

# 署名鍵。空のままにすると data/secret_key に自動生成されます。
# 複数サーバーで共有する場合などは、次のコマンドで生成した値を設定してください。
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
# SECRET_KEY = ''

# データ保存先。可能なら公開ディレクトリ（public_html 等）の外を指定してください。
# DATA_DIR = '/home/USERNAME/maintainview-data'

# 開発時のみ True（エラー時にトレースバックを表示します）
# DEBUG = False

# デモサイト用の読み取り専用モード
# READ_ONLY_MODE = False
# 読み取り専用モードの案内帯に表示するリンク（空文字で非表示）
# DEMO_INFO_URL = 'https://monou.jp'

# HTTPS で運用している場合は True を推奨（None は自動判定）
# SESSION_COOKIE_SECURE = True

# ログインセッションの有効期間（秒）
# SESSION_LIFETIME = 60 * 60 * 24 * 7

# リバースプロキシ（nginx 等）の背後で動かす場合のみ True
# TRUST_PROXY_HEADERS = False

# 期限アラートの閾値（日数）
# ALERT_THRESHOLD_WARNING = 30
# ALERT_THRESHOLD_DANGER = 7

# アップロード上限と許可する拡張子
# MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# ALLOWED_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg', '.gif', '.txt', '.csv', '.xlsx', '.docx', '.pptx', '.zip'}
