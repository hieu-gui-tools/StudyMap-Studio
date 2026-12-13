"""DatabaseManager: SQLite WAL engine, FK enforcement, integrity check, backup & restore."""

from __future__ import annotations

import os
import shutil
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import study_map_studio.models  # noqa: F401
from study_map_studio.core.exceptions import DatabaseError


class DatabaseManager:
    """Manages SQLAlchemy Engine, Sessions, integrity checks, and atomic backups."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path) if str(db_path) != ":memory:" else None
        if self._db_path is not None:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            self._url = f"sqlite:///{self._db_path.as_posix()}"
        else:
            self._url = "sqlite:///:memory:"

        self.engine: Engine = create_engine(
            self._url,
            future=True,
            connect_args={"check_same_thread": False},
        )
        self._attach_sqlite_pragmas(self.engine, is_memory=(self._db_path is None))
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )

    @property
    def url(self) -> str:
        return self._url

    @property
    def db_path(self) -> Path | None:
        return self._db_path

    @staticmethod
    def _attach_sqlite_pragmas(engine: Engine, is_memory: bool) -> None:
        @event.listens_for(engine, "connect")
        def _on_connect(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def check_integrity(self) -> tuple[bool, str]:
        """Run SQLite PRAGMA integrity_check and foreign_key_check."""
        with self.engine.connect() as conn:
            row = conn.exec_driver_sql("PRAGMA integrity_check;").fetchone()
            status = row[0] if row else "unknown"
            fk_issues = conn.exec_driver_sql("PRAGMA foreign_key_check;").fetchall()
        if status != "ok" or fk_issues:
            return False, f"integrity={status}, fk_issues={len(fk_issues)}"
        return True, "ok"

    def backup_to(self, dest_path: Path) -> Path:
        """Create a consistent hot backup using SQLite online backup API."""
        if self._db_path is None or not self._db_path.is_file():
            raise DatabaseError("Không tìm thấy tệp cơ sở dữ liệu để sao lưu.")
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_dest = dest.with_name(f".{dest.name}.{uuid.uuid4().hex}.tmp")
        src_conn = sqlite3.connect(str(self._db_path))
        dst_conn = sqlite3.connect(str(tmp_dest))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
        os.replace(tmp_dest, dest)
        return dest

    def restore_from(self, src_path: Path) -> None:
        """Validate a backup SQLite file, then replace the active database safely."""
        if self._db_path is None:
            raise DatabaseError("Không thể khôi phục vào CSDL bộ nhớ.")
        src = Path(src_path)
        if not src.is_file():
            raise DatabaseError("Tệp sao lưu không tồn tại.")

        # Validate source backup before touching active DB
        check_conn = sqlite3.connect(str(src))
        try:
            row = check_conn.execute("PRAGMA integrity_check;").fetchone()
            if not row or row[0] != "ok":
                raise DatabaseError("Tệp sao lưu bị lỗi hoặc không hợp lệ.")
        except sqlite3.DatabaseError as exc:
            raise DatabaseError(f"Tệp không phải cơ sở dữ liệu SQLite hợp lệ: {exc}") from exc
        finally:
            check_conn.close()

        self.dispose()
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{self._db_path}{suffix}")
            if sidecar.exists():
                sidecar.unlink(missing_ok=True)

        tmp_target = self._db_path.with_name(f".restore.{uuid.uuid4().hex}.tmp")
        shutil.copy2(src, tmp_target)
        os.replace(tmp_target, self._db_path)

        # Rebind engine
        self.engine = create_engine(
            self._url,
            future=True,
            connect_args={"check_same_thread": False},
        )
        self._attach_sqlite_pragmas(self.engine, is_memory=False)
        self.SessionLocal.configure(bind=self.engine)

    def dispose(self) -> None:
        self.engine.dispose()
