"""
SQLAlchemy ORM models for Campus Market application.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func as sql_func

# Import pgvector extension for vector operations
from pgvector.sqlalchemy import Vector

Base = declarative_base()


class UserRole(PyEnum):
    """User role enumeration."""
    STUDENT = "student"
    FACULTY = "faculty"
    STAFF = "staff"
    ADMIN = "admin"


class UserStatus(PyEnum):
    """User status enumeration."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    BANNED = "banned"


class ListingStatus(PyEnum):
    """Listing status enumeration."""
    DRAFT = "draft"
    ACTIVE = "active"
    SOLD = "sold"
    EXPIRED = "expired"
    REMOVED = "removed"


class ListingCategory(PyEnum):
    """Listing category enumeration."""
    TEXTBOOKS = "textbooks"
    ELECTRONICS = "electronics"
    FURNITURE = "furniture"
    CLOTHING = "clothing"
    SPORTS = "sports"
    OTHER = "other"


class TransactionStatus(PyEnum):
    """Transaction status enumeration."""
    PENDING = "pending"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class ReportStatus(PyEnum):
    """Report status enumeration."""
    PENDING = "pending"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class EventType(PyEnum):
    """User event type enumeration."""
    LOGIN = "login"
    LOGOUT = "logout"
    LISTING_CREATED = "listing_created"
    LISTING_UPDATED = "listing_updated"
    LISTING_DELETED = "listing_deleted"
    TRANSACTION_CREATED = "transaction_created"
    TRANSACTION_COMPLETED = "transaction_completed"
    REVIEW_CREATED = "review_created"
    PROFILE_UPDATED = "profile_updated"


class University(Base):
    """University model."""
    __tablename__ = "universities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    domain: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    location: Mapped[str] = mapped_column(String(255), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    users = relationship("User", back_populates="university")
    listings = relationship("Listing", back_populates="university")
    uni_docs = relationship("UniDoc", back_populates="university")

    def __repr__(self) -> str:
        return f"<University(id={self.id}, name='{self.name}')>"


class User(Base):
    """User model."""
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False, default=UserRole.STUDENT)
    status: Mapped[UserStatus] = mapped_column(Enum(UserStatus), nullable=False, default=UserStatus.ACTIVE)
    university_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("universities.id"), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    university = relationship("University", back_populates="users")
    profile = relationship("Profile", back_populates="user", uselist=False)
    listings = relationship("Listing", back_populates="user")
    sent_follows = relationship("Follow", back_populates="follower", foreign_keys="Follow.follower_id")
    received_follows = relationship("Follow", back_populates="following", foreign_keys="Follow.following_id")
    reviews_given = relationship("Review", back_populates="reviewer", foreign_keys="Review.reviewer_id")
    reviews_received = relationship("Review", back_populates="reviewee", foreign_keys="Review.reviewee_id")
    transactions_as_buyer = relationship("Transaction", back_populates="buyer", foreign_keys="Transaction.buyer_id")
    transactions_as_seller = relationship("Transaction", back_populates="seller", foreign_keys="Transaction.seller_id")
    reports_made = relationship("Report", back_populates="reporter", foreign_keys="Report.reporter_id")
    reports_received = relationship("Report", back_populates="reported_user", foreign_keys="Report.reported_user_id")
    audit_logs = relationship("AuditLog", back_populates="user")
    memories = relationship("Memory", back_populates="user")
    user_events = relationship("UserEvent", back_populates="user")

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email='{self.email}')>"


class Profile(Base):
    """User profile model."""
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, unique=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    date_of_birth: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    graduation_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    major: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="profile")

    def __repr__(self) -> str:
        return f"<Profile(id={self.id}, user_id={self.user_id})>"


class Listing(Base):
    """Listing model."""
    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    university_id: Mapped[int] = mapped_column(Integer, ForeignKey("universities.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    category: Mapped[ListingCategory] = mapped_column(Enum(ListingCategory), nullable=False)
    status: Mapped[ListingStatus] = mapped_column(Enum(ListingStatus), nullable=False, default=ListingStatus.DRAFT)
    condition: Mapped[str] = mapped_column(String(50), nullable=False)  # new, like_new, good, fair, poor
    images: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    tags: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    is_negotiable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    view_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="listings")
    university = relationship("University", back_populates="listings")
    transactions = relationship("Transaction", back_populates="listing")
    reviews = relationship("Review", back_populates="listing")

    # Indexes
    __table_args__ = (
        Index("idx_listing_status", "status"),
        Index("idx_listing_category", "category"),
        Index("idx_listing_university", "university_id"),
        Index("idx_listing_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Listing(id={self.id}, title='{self.title}')>"


class Follow(Base):
    """Follow relationship model."""
    __tablename__ = "follows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    follower_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    following_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )

    # Relationships
    follower = relationship("User", back_populates="sent_follows", foreign_keys=[follower_id])
    following = relationship("User", back_populates="received_follows", foreign_keys=[following_id])

    # Constraints
    __table_args__ = (
        UniqueConstraint("follower_id", "following_id", name="unique_follow"),
        Index("idx_follow_follower", "follower_id"),
        Index("idx_follow_following", "following_id"),
    )

    def __repr__(self) -> str:
        return f"<Follow(follower_id={self.follower_id}, following_id={self.following_id})>"


class Review(Base):
    """Review model."""
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    reviewer_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    reviewee_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    listing_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("listings.id"), nullable=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5 stars
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    reviewer = relationship("User", back_populates="reviews_given", foreign_keys=[reviewer_id])
    reviewee = relationship("User", back_populates="reviews_received", foreign_keys=[reviewee_id])
    listing = relationship("Listing", back_populates="reviews")

    # Constraints
    __table_args__ = (
        UniqueConstraint("reviewer_id", "reviewee_id", "listing_id", name="unique_review"),
        Index("idx_review_reviewee", "reviewee_id"),
        Index("idx_review_rating", "rating"),
    )

    def __repr__(self) -> str:
        return f"<Review(id={self.id}, rating={self.rating})>"


class Transaction(Base):
    """Transaction model."""
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    buyer_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    seller_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    listing_id: Mapped[int] = mapped_column(Integer, ForeignKey("listings.id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[TransactionStatus] = mapped_column(Enum(TransactionStatus), nullable=False, default=TransactionStatus.PENDING)
    payment_intent_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    payment_method_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    buyer = relationship("User", back_populates="transactions_as_buyer", foreign_keys=[buyer_id])
    seller = relationship("User", back_populates="transactions_as_seller", foreign_keys=[seller_id])
    listing = relationship("Listing", back_populates="transactions")

    # Indexes
    __table_args__ = (
        Index("idx_transaction_buyer", "buyer_id"),
        Index("idx_transaction_seller", "seller_id"),
        Index("idx_transaction_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<Transaction(id={self.id}, amount={self.amount})>"


class Report(Base):
    """Report model."""
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    reporter_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    reported_user_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    listing_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("listings.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ReportStatus] = mapped_column(Enum(ReportStatus), nullable=False, default=ReportStatus.PENDING)
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    reporter = relationship("User", back_populates="reports_made", foreign_keys=[reporter_id])
    reported_user = relationship("User", back_populates="reports_received", foreign_keys=[reported_user_id])

    # Indexes
    __table_args__ = (
        Index("idx_report_status", "status"),
        Index("idx_report_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Report(id={self.id}, reason='{self.reason}')>"


class AuditLog(Base):
    """Audit log model."""
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    old_values: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    new_values: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="audit_logs")

    # Indexes
    __table_args__ = (
        Index("idx_audit_user", "user_id"),
        Index("idx_audit_action", "action"),
        Index("idx_audit_resource", "resource_type", "resource_id"),
        Index("idx_audit_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action='{self.action}')>"


class Memory(Base):
    """Memory model for AI features."""
    __tablename__ = "memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    memory_type: Mapped[str] = mapped_column(String(50), nullable=False)  # preference, interaction, etc.
    meta_data: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="memories")

    # Indexes
    __table_args__ = (
        Index("idx_memory_user", "user_id"),
        Index("idx_memory_type", "memory_type"),
    )

    def __repr__(self) -> str:
        return f"<Memory(id={self.id}, title='{self.title}')>"


class UniDoc(Base):
    """University document model with vector embeddings."""
    __tablename__ = "uni_docs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    university_id: Mapped[int] = mapped_column(Integer, ForeignKey("universities.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    doc_type: Mapped[str] = mapped_column(String(50), nullable=False)  # handbook, policy, etc.
    file_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    embedding: Mapped[Optional[list]] = mapped_column(Vector(1536), nullable=True)
    meta_data: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), onupdate=sql_func.now(), nullable=False
    )

    # Relationships
    university = relationship("University", back_populates="uni_docs")

    # Indexes
    __table_args__ = (
        Index("idx_uni_doc_university", "university_id"),
        Index("idx_uni_doc_type", "doc_type"),
    )

    def __repr__(self) -> str:
        return f"<UniDoc(id={self.id}, title='{self.title}')>"


class UserEvent(Base):
    """User event tracking model."""
    __tablename__ = "user_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    event_type: Mapped[EventType] = mapped_column(Enum(EventType), nullable=False)
    event_data: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="user_events")

    # Indexes
    __table_args__ = (
        Index("idx_user_event_user", "user_id"),
        Index("idx_user_event_type", "event_type"),
        Index("idx_user_event_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<UserEvent(id={self.id}, event_type='{self.event_type}')>"
