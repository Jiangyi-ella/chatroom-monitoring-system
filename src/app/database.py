# """Database setup for monitor system."""

# import os

# from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
# from sqlalchemy.orm import DeclarativeBase


# def _normalize_database_url(url: str) -> str:
#     """Normalize DSN to SQLAlchemy async driver URLs."""
#     if url.startswith("mysql://"):
#         return url.replace("mysql://", "mysql+aiomysql://", 1)
#     if url.startswith("mysql+pymysql://"):
#         return url.replace("mysql+pymysql://", "mysql+aiomysql://", 1)
#     return url


# # Default to SQLite for local dev/tests. Use DATABASE_URL to switch to MySQL.
# DATABASE_URL = _normalize_database_url(
#     os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./monitor_system.db")
# )


# class Base(DeclarativeBase):
#     """Base class for ORM models."""


# engine = create_async_engine(DATABASE_URL, echo=False, future=True, pool_pre_ping=True)
# AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


# async def get_db() -> AsyncSession:
#     async with AsyncSessionLocal() as session:
#         yield session


"""Database setup for monitor system."""

import os
import sys

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


def resource_path(relative_path):
    """获取资源的绝对路径，兼容开发和 PyInstaller 打包后的环境"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/app -> 仓库根
    return os.path.join(base_path, relative_path)


def _normalize_database_url(url: str) -> str:
    """Normalize DSN to SQLAlchemy async driver URLs."""
    if url.startswith("mysql://"):
        return url.replace("mysql://", "mysql+aiomysql://", 1)
    if url.startswith("mysql+pymysql://"):
        return url.replace("mysql+pymysql://", "mysql+aiomysql://", 1)
    return url


# 默认使用 SQLite，支持环境变量覆盖
_DB_PATH = os.getenv("MONITOR_DB_PATH", resource_path("monitor_system.db"))
DATABASE_URL = _normalize_database_url(
    os.getenv("DATABASE_URL", f"sqlite+aiosqlite:///{_DB_PATH}")
)


class Base(DeclarativeBase):
    """Base class for ORM models."""


engine = create_async_engine(DATABASE_URL, echo=False, future=True, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session