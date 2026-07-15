from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import JSON, Float, ForeignKey, Index, Integer, String, Text, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

class Base(DeclarativeBase):
    pass

class Project(Base):
    __tablename__ = 'projects'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    db_dialect: Mapped[str] = mapped_column(String(20), nullable=False, comment='postgresql | mysql')
    db_host: Mapped[str] = mapped_column(String(255), nullable=False)
    db_port: Mapped[int] = mapped_column(Integer, nullable=False)
    db_name: Mapped[str] = mapped_column(String(255), nullable=False)
    db_user: Mapped[str] = mapped_column(String(255), nullable=False)
    db_password: Mapped[str] = mapped_column(String(512), nullable=False, comment='Encrypted at-rest')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    schema_metadata: Mapped[list[SchemaMetadata]] = relationship(back_populates='project', cascade='all, delete-orphan')
    document_chunks: Mapped[list[DocumentChunk]] = relationship(back_populates='project', cascade='all, delete-orphan')
    query_logs: Mapped[list[QueryLog]] = relationship(back_populates='project', cascade='all, delete-orphan')

    def __repr__(self) -> str:
        return f'<Project(id={self.id!r}, name={self.name!r}, dialect={self.db_dialect!r})>'

class SchemaMetadata(Base):
    __tablename__ = 'schema_metadata'
    __table_args__ = (Index('ix_schema_metadata_project_id', 'project_id'),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False)
    table_name: Mapped[str] = mapped_column(String(255), nullable=False)
    column_name: Mapped[str] = mapped_column(String(255), nullable=False)
    data_type: Mapped[str] = mapped_column(String(128), nullable=False)
    is_nullable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_primary_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment='LLM-generated column description')
    embedding = mapped_column(Vector(384), nullable=True)
    project: Mapped[Project] = relationship(back_populates='schema_metadata')

    def __repr__(self) -> str:
        return f'<SchemaMetadata(table={self.table_name!r}, column={self.column_name!r})>'

class DocumentChunk(Base):
    __tablename__ = 'document_chunks'
    __table_args__ = (Index('ix_document_chunks_project_id', 'project_id'),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False)
    source_file: Mapped[str] = mapped_column(String(512), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding = mapped_column(Vector(384), nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True, comment='Page number, section, etc.')
    project: Mapped[Project] = relationship(back_populates='document_chunks')

    def __repr__(self) -> str:
        return f'<DocumentChunk(source={self.source_file!r}, chunk={self.chunk_index})>'

class QueryLog(Base):
    __tablename__ = 'query_logs'
    __table_args__ = (Index('ix_query_logs_project_id', 'project_id'),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    route: Mapped[str] = mapped_column(String(20), nullable=False, comment='sql | rag | hybrid')
    sql_generated: Mapped[str | None] = mapped_column(Text, nullable=True)
    sql_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    rag_chunks_used: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    guardrail_flags: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    project: Mapped[Project] = relationship(back_populates='query_logs')

    def __repr__(self) -> str:
        return f'<QueryLog(id={self.id!r}, route={self.route!r})>'

def create_all_tables(engine: Engine) -> None:
    Base.metadata.create_all(engine)