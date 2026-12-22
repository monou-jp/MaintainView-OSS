#!/usr/bin/env python3
"""MaintainView 管理コマンド。

使い方:
    python manage.py init                 データベースを初期化（テーブル作成）
    python manage.py createadmin          管理者ユーザーを作成
    python manage.py resetpassword EMAIL  ユーザーのパスワードを再設定
    python manage.py unlock EMAIL         ログイン試行制限を解除
    python manage.py seed [--yes]         デモ用サンプルデータを投入（既存データは削除されます）
    python manage.py runserver [--host H] [--port P]   開発用サーバーを起動
    python manage.py check                設定内容を確認
"""
import argparse
import getpass
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
if os.path.isdir(os.path.join(BASE_DIR, 'lib')):
    sys.path.insert(0, os.path.join(BASE_DIR, 'lib'))


def _prompt_password():
    from maintainview.auth import validate_password
    while True:
        password = getpass.getpass('パスワード: ')
        error = validate_password(password)
        if error:
            print(error)
            continue
        if password != getpass.getpass('パスワード（確認）: '):
            print('パスワードが一致しません。')
            continue
        return password


def cmd_init(args):
    from maintainview import settings
    print(f'データベース: {settings.DB_PATH}')
    print(f'アップロード先: {settings.UPLOAD_DIR}')
    print('初期化しました。')


def cmd_createadmin(args):
    from maintainview.auth import find_user_by_email, hash_password
    from maintainview.models import User
    email = (args.email or input('メールアドレス: ')).strip().lower()
    if find_user_by_email(email):
        sys.exit(f'エラー: {email} は既に登録されています。')
    User.create(email=email, password_hash=hash_password(_prompt_password()), role='admin')
    print(f'管理者 {email} を作成しました。')


def cmd_resetpassword(args):
    from maintainview.auth import find_user_by_email, hash_password
    from maintainview.models import LoginAttempt
    user = find_user_by_email(args.email)
    if user is None:
        sys.exit(f'エラー: {args.email} は登録されていません。')
    user.password_hash = hash_password(_prompt_password())
    user.is_active = True
    user.save()
    LoginAttempt.delete().where(LoginAttempt.email == user.email.lower()).execute()
    print(f'{user.email} のパスワードを再設定しました。')


def cmd_unlock(args):
    from maintainview.models import LoginAttempt
    n = LoginAttempt.delete().where(LoginAttempt.email == args.email.strip().lower()).execute()
    print(f'{n} 件の試行履歴を削除しました。')


def cmd_seed(args):
    from maintainview.seed import seed_data
    if not args.yes:
        answer = input('既存のデータはすべて削除されます。続行しますか？ [y/N]: ')
        if answer.strip().lower() != 'y':
            print('中止しました。')
            return
    seed_data()


def cmd_runserver(args):
    from bottle import run
    from maintainview import settings
    from maintainview.app import app
    run(app, host=args.host, port=args.port, debug=settings.DEBUG, reloader=settings.DEBUG)


def cmd_check(args):
    from maintainview import __version__, settings
    from maintainview.models import User
    print(f'MaintainView {__version__}')
    print(f'  BASE_DIR       : {settings.BASE_DIR}')
    print(f'  DB_PATH        : {settings.DB_PATH}')
    print(f'  UPLOAD_DIR     : {settings.UPLOAD_DIR}')
    print(f'  DEBUG          : {settings.DEBUG}')
    print(f'  READ_ONLY_MODE : {settings.READ_ONLY_MODE}')
    print(f'  管理者数       : {User.select().where(User.role == "admin").count()}')
    if settings.DEBUG:
        print('警告: DEBUG が有効です。本番環境では無効にしてください。')


def main():
    parser = argparse.ArgumentParser(description='MaintainView 管理コマンド')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init', help='データベースを初期化').set_defaults(func=cmd_init)
    p = sub.add_parser('createadmin', help='管理者ユーザーを作成')
    p.add_argument('--email')
    p.set_defaults(func=cmd_createadmin)
    p = sub.add_parser('resetpassword', help='パスワードを再設定')
    p.add_argument('email')
    p.set_defaults(func=cmd_resetpassword)
    p = sub.add_parser('unlock', help='ログイン試行制限を解除')
    p.add_argument('email')
    p.set_defaults(func=cmd_unlock)
    p = sub.add_parser('seed', help='デモ用サンプルデータを投入')
    p.add_argument('--yes', action='store_true', help='確認せずに実行')
    p.set_defaults(func=cmd_seed)
    p = sub.add_parser('runserver', help='開発用サーバーを起動')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8080)
    p.set_defaults(func=cmd_runserver)
    sub.add_parser('check', help='設定内容を確認').set_defaults(func=cmd_check)

    args = parser.parse_args()
    from maintainview.app import bootstrap
    bootstrap()
    args.func(args)


if __name__ == '__main__':
    main()
