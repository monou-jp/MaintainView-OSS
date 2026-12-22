import datetime

from peewee import (
    BooleanField, CharField, DateField, DateTimeField, DeferredForeignKey,
    ForeignKeyField, IntegerField, Model, Proxy, SqliteDatabase, TextField,
)

from . import settings

db = Proxy()


class ReadOnlyError(Exception):
    """READ_ONLY_MODE 中に書き込みを行おうとした。"""


def set_db(database):
    db.initialize(database)


def _check_writable():
    if settings.READ_ONLY_MODE:
        raise ReadOnlyError("Database is in read-only mode.")


class BaseModel(Model):
    class Meta:
        database = db

    def save(self, *args, **kwargs):
        _check_writable()
        if hasattr(self, 'updated_at'):
            self.updated_at = datetime.datetime.now()
        return super().save(*args, **kwargs)

    def delete_instance(self, *args, **kwargs):
        _check_writable()
        return super().delete_instance(*args, **kwargs)

    @classmethod
    def create(cls, **query):
        _check_writable()
        return super().create(**query)


class Client(BaseModel):
    name = CharField()
    display_name = CharField()
    client_memo = TextField(null=True)
    internal_memo = TextField(null=True)
    is_active = BooleanField(default=True)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class User(BaseModel):
    email = CharField(unique=True)
    password_hash = CharField()
    role = CharField()  # 'admin' or 'client'
    client = ForeignKeyField(Client, backref='users', null=True)
    is_active = BooleanField(default=True)
    last_login_at = DateTimeField(null=True)
    created_at = DateTimeField(default=datetime.datetime.now)

    @property
    def can_login(self):
        if not self.is_active:
            return False
        if self.role == 'client':
            return self.client is not None and self.client.is_active
        return self.role == 'admin'


class Site(BaseModel):
    client = ForeignKeyField(Client, backref='sites')
    name = CharField()
    url = CharField(null=True)
    contract_type = CharField(null=True)
    contract_start_date = DateField(null=True)
    contract_end_date = DateField(null=True)
    renewal_date = DateField(null=True)
    domain_expire_date = DateField(null=True)
    ssl_expire_date = DateField(null=True)
    client_note = TextField(null=True)
    internal_note = TextField(null=True)
    is_active = BooleanField(default=True)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class MaintenanceLog(BaseModel):
    site = ForeignKeyField(Site, backref='logs')
    performed_at = DateField()
    category = CharField()
    summary = CharField()
    details = TextField(null=True)
    internal_note = TextField(null=True)
    is_visible_to_client = BooleanField(default=True)
    is_important = BooleanField(default=False)
    created_by = ForeignKeyField(User, backref='logs', null=True)
    related_request = DeferredForeignKey('Request', backref='maintenance_logs', null=True)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class Request(BaseModel):
    STATUSES = ('new', 'in_progress', 'done')
    PRIORITIES = ('normal', 'high')

    client = ForeignKeyField(Client, backref='requests')
    site = ForeignKeyField(Site, backref='requests', null=True)  # null = 全体
    subject = CharField()
    body = TextField()
    priority = CharField(default='normal')  # normal, high
    status = CharField(default='new')  # new, in_progress, done
    internal_note = TextField(null=True)
    created_by = ForeignKeyField(User, backref='requests')
    assigned_to = ForeignKeyField(User, backref='assigned_requests', null=True)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class RequestMessage(BaseModel):
    request = ForeignKeyField(Request, backref='messages')
    author_user = ForeignKeyField(User, backref='request_messages')
    author_role = CharField()  # admin, client
    body = TextField()
    shared_file = DeferredForeignKey('SharedFile', backref='request_messages', null=True)
    created_at = DateTimeField(default=datetime.datetime.now)


class LogTemplate(BaseModel):
    name = CharField()
    category = CharField()
    summary = CharField()
    details = TextField(null=True)
    is_active = BooleanField(default=True)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class DisplayLabel(BaseModel):
    """v1.4 以前のラベル設定（互換のため残置。v1.5 以降は AppSetting を使用）。"""
    key = CharField(unique=True)
    value = CharField()


class AppSetting(BaseModel):
    key = CharField(unique=True)
    value = TextField()
    updated_at = DateTimeField(default=datetime.datetime.now)


class Notice(BaseModel):
    site = ForeignKeyField(Site, backref='notices')
    title = CharField()
    body = TextField()
    start_date = DateField(null=True)
    end_date = DateField(null=True)
    is_visible_to_client = BooleanField(default=True)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class SharedFile(BaseModel):
    site = ForeignKeyField(Site, backref='shared_files', null=True)
    request = ForeignKeyField(Request, backref='shared_files', null=True)
    uploaded_by = ForeignKeyField(User, backref='uploaded_files')
    title = CharField()
    description = TextField(null=True)
    category = CharField(null=True)
    original_filename = CharField()
    stored_path = CharField()
    size_bytes = IntegerField()
    content_type = CharField(null=True)
    client_visible = BooleanField(default=True)
    is_deleted = BooleanField(default=False)
    created_at = DateTimeField(default=datetime.datetime.now)
    updated_at = DateTimeField(default=datetime.datetime.now)


class LoginAttempt(BaseModel):
    """ログイン試行履歴（総当たり攻撃対策）。読み取り専用モードでも記録する。"""
    email = CharField(index=True)
    ip_address = CharField(index=True, null=True)
    success = BooleanField(default=False)
    created_at = DateTimeField(default=datetime.datetime.now, index=True)

    def save(self, *args, **kwargs):
        return Model.save(self, *args, **kwargs)

    @classmethod
    def create(cls, **query):
        return Model.create.__func__(cls, **query)


ALL_MODELS = [User, Client, Site, MaintenanceLog, Notice, LogTemplate, DisplayLabel,
              AppSetting, Request, RequestMessage, SharedFile, LoginAttempt]


def open_database(path):
    """SQLite データベースを開いて Proxy に設定する。"""
    # 共有サーバーのネットワークファイルシステムでも安全なように WAL は使わない
    database = SqliteDatabase(path, pragmas={'busy_timeout': 5000})
    set_db(database)
    return database


def init_db():
    """テーブルを作成する（既存テーブルはそのまま）。"""
    db.connect(reuse_if_open=True)
    db.create_tables(ALL_MODELS, safe=True)
