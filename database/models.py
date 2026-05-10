from datetime import date, datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from . import Base

class User(Base):
    __tablename__ = 'users'
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=True)
    balance: Mapped[int] = mapped_column(Integer, server_default="0")
    daily_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    daily_token_used_at: Mapped[date] = mapped_column(Date, nullable=True)
    general_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), nullable=True)
    plan: Mapped["Plan"] = relationship(back_populates="users")
    phone_number: Mapped[str] = mapped_column(String(20), nullable=True)
    is_active: Mapped[str] = mapped_column(String(20), server_default="active")
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    voice_replies_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    ai_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    timezone: Mapped[str] = mapped_column(String(64), server_default="Asia/Tashkent")
    task_limit: Mapped[int] = mapped_column(Integer, server_default="10")
    created_at: Mapped[datetime] = mapped_column(default=func.now())
    updated_at: Mapped[datetime] = mapped_column(default=func.now(), onupdate=func.now())

class Plan(Base):
    __tablename__ = 'plans'
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    referral_bonus: Mapped[int]
    daily_tokens: Mapped[int]
    monthly_price: Mapped[int]
    users: Mapped[list["User"]] = relationship(back_populates="plan")
    
    def __str__(self) -> str:
        return self.name

class Config(Base):
    __tablename__ = 'config'
    id: Mapped[int] = mapped_column(primary_key=True)
    default_plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), server_default="1")
    bonus_general_tokens: Mapped[int] = mapped_column(server_default="0")
    bonus_tokens: Mapped[int] = mapped_column(server_default="0")
    bonus_tokens_for_referral_user: Mapped[int] = mapped_column(server_default="0")
    updated_at: Mapped[datetime] = mapped_column(default=func.now(), onupdate=func.now())

class Referral(Base):
    __tablename__= 'referrals'
    
    id: Mapped[int] = mapped_column(primary_key=True)
    inviter_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.telegram_id"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.telegram_id"), index=True)
    
    created_at: Mapped[datetime] = mapped_column(default=func.now())

class Price(Base):
    __tablename__= 'prices'
    
    id: Mapped[int] = mapped_column(primary_key=True)
    tokens_count: Mapped[int]
    price: Mapped[int]
    
    created_at: Mapped[datetime] = mapped_column(default=func.now())

class Task(Base):
    __tablename__ = 'tasks'
    
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    priority: Mapped[int] = mapped_column(Integer, server_default="2")
    schedule_type: Mapped[str] = mapped_column(String(50))
    schedule_kwargs: Mapped[str] = mapped_column(Text)
    job_id: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(default=func.now(), onupdate=func.now())


class ProcessedMessage(Base):
    __tablename__ = "processed_messages"
    __table_args__ = (UniqueConstraint("chat_id", "message_id", name="uq_processed_messages_chat_message"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    message_id: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(default=func.now())

class Channel(Base):
    __tablename__ = "channels"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")