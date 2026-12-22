from pathlib import Path
from datetime import datetime
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String, Text, DateTime, Integer, select, delete
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from app.config import settings

if settings.database_url.startswith("sqlite"):
    db_path = settings.database_url.split("///", 1)[-1]
    if db_path and db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    project: Mapped[str] = mapped_column(String(120), default="general", index=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    project: Mapped[str] = mapped_column(String(120), default="general")
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(80))
    payload: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SelectedRepository(Base):
    __tablename__ = "selected_repositories"
    owner_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository: Mapped[str] = mapped_column(String(255))

class GitHubConnection(Base):
    __tablename__ = "github_connections"
    owner_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    encrypted_token: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

def _fernet(owner_id: int) -> Fernet:
    # Encryption key is derived from the private bot token; no GitHub secret is needed in Amvera.
    material = f"{settings.bot_token}:{owner_id}:wanasai-github-token-v1".encode()
    key = base64.urlsafe_b64encode(hashlib.sha256(material).digest())
    return Fernet(key)

def encrypt_github_token(owner_id: int, token: str) -> str:
    return _fernet(owner_id).encrypt(token.encode()).decode()

def decrypt_github_token(owner_id: int, encrypted: str) -> str:
    try:
        return _fernet(owner_id).decrypt(encrypted.encode()).decode()
    except (InvalidToken, ValueError):
        raise RuntimeError("Не удалось расшифровать GitHub-токен. Подключи GitHub заново.")

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def save_message(owner_id, project, role, content):
    async with Session() as s:
        s.add(Conversation(owner_id=owner_id, project=project, role=role, content=content[:30000]))
        await s.commit()

async def history(owner_id, project, limit=12):
    async with Session() as s:
        rows = (await s.execute(select(Conversation).where(Conversation.owner_id == owner_id, Conversation.project == project).order_by(Conversation.id.desc()).limit(limit))).scalars().all()
        return [{"role": x.role, "content": x.content} for x in reversed(rows)]

async def add_memory(owner_id, project, content):
    async with Session() as s:
        s.add(Memory(owner_id=owner_id, project=project, content=content[:12000]))
        await s.commit()

async def get_memories(owner_id, project, limit=12):
    async with Session() as s:
        rows = (await s.execute(select(Memory).where(Memory.owner_id == owner_id, Memory.project.in_([project, "general"])).order_by(Memory.id.desc()).limit(limit))).scalars().all()
        return [x.content for x in reversed(rows)]

async def create_approval(owner_id, action, payload):
    async with Session() as s:
        item = Approval(owner_id=owner_id, action=action, payload=payload)
        s.add(item)
        await s.flush()
        await s.commit()
        return item.id

async def get_approval(aid, owner_id):
    async with Session() as s:
        return (await s.execute(select(Approval).where(Approval.id == aid, Approval.owner_id == owner_id, Approval.status == "pending"))).scalar_one_or_none()

async def set_approval_status(aid, status):
    async with Session() as s:
        item = await s.get(Approval, aid)
        if item:
            item.status = status
            await s.commit()

async def set_selected_repository(owner_id: int, repository: str):
    async with Session() as s:
        item = await s.get(SelectedRepository, owner_id)
        if item:
            item.repository = repository
        else:
            s.add(SelectedRepository(owner_id=owner_id, repository=repository))
        await s.commit()

async def get_selected_repository(owner_id: int):
    async with Session() as s:
        item = await s.get(SelectedRepository, owner_id)
        return item.repository if item else None

async def save_github_token(owner_id: int, token: str):
    encrypted = encrypt_github_token(owner_id, token)
    async with Session() as s:
        item = await s.get(GitHubConnection, owner_id)
        if item:
            item.encrypted_token = encrypted
        else:
            s.add(GitHubConnection(owner_id=owner_id, encrypted_token=encrypted))
        await s.commit()

async def get_github_token(owner_id: int):
    async with Session() as s:
        item = await s.get(GitHubConnection, owner_id)
        return decrypt_github_token(owner_id, item.encrypted_token) if item else None

async def disconnect_github(owner_id: int):
    async with Session() as s:
        await s.execute(delete(GitHubConnection).where(GitHubConnection.owner_id == owner_id))
        await s.execute(delete(SelectedRepository).where(SelectedRepository.owner_id == owner_id))
        await s.commit()
