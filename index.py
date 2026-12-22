#!/usr/bin/env python3
"""MaintainView のエントリーポイント。

- CGI:       Web サーバーから実行されると自動で CGI モードで動作します。
             （1行目の Python のパスはサーバーに合わせて変更してください）
- 開発用:     python index.py  →  http://localhost:8080
- WSGI:      application オブジェクトを WSGI サーバー（gunicorn / mod_wsgi 等）に渡してください。
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
# pip install -t lib でインストールしたライブラリ（共有サーバー向け）
if os.path.isdir(os.path.join(BASE_DIR, 'lib')):
    sys.path.insert(0, os.path.join(BASE_DIR, 'lib'))

from maintainview.app import bootstrap  # noqa: E402

application = bootstrap()


def main():
    from bottle import run
    from maintainview import settings

    if os.environ.get('GATEWAY_INTERFACE', '').startswith('CGI'):
        run(application, server='cgi', quiet=True)
    else:
        host = os.environ.get('MAINTAINVIEW_HOST', '127.0.0.1')
        port = int(os.environ.get('MAINTAINVIEW_PORT', '8080'))
        run(application, host=host, port=port, debug=settings.DEBUG, reloader=settings.DEBUG)


if __name__ == '__main__':
    main()
