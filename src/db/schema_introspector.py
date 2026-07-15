from __future__ import annotations
import logging
import uuid
from typing import Any
from langchain_groq import ChatGroq
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from src.config import settings
from src.db.models import SchemaMetadata
logger = logging.getLogger(__name__)
_BATCH_SIZE = 40

class SchemaIntrospector:

    @staticmethod
    def introspect(engine: Engine) -> list[dict[str, Any]]:
        inspector = sa_inspect(engine)
        schema_info: list[dict[str, Any]] = []
        for table_name in inspector.get_table_names():
            pk_columns: set[str] = set()
            pk_constraint = inspector.get_pk_constraint(table_name)
            if pk_constraint:
                pk_columns = set(pk_constraint.get('constrained_columns', []))
            fk_map: dict[str, str] = {}
            for fk in inspector.get_foreign_keys(table_name):
                referred = f"{fk['referred_table']}.{fk['referred_columns'][0]}" if fk.get('referred_columns') else fk.get('referred_table', '')
                for col in fk.get('constrained_columns', []):
                    fk_map[col] = referred
            for column in inspector.get_columns(table_name):
                col_name = column['name']
                schema_info.append({'table_name': table_name, 'column_name': col_name, 'data_type': str(column['type']), 'is_nullable': column.get('nullable', True), 'is_primary_key': col_name in pk_columns, 'foreign_key': fk_map.get(col_name)})
        logger.info('Introspected %d columns across %d tables.', len(schema_info), len({c['table_name'] for c in schema_info}))
        return schema_info

    @staticmethod
    def generate_descriptions(schema_info: list[dict[str, Any]], llm_client: ChatGroq | None=None) -> list[dict[str, Any]]:
        if llm_client is None:
            llm_client = ChatGroq(model=settings.llm.sql_model, api_key=settings.groq_api_key, temperature=0.0)
        enriched: list[dict[str, Any]] = []
        for batch_start in range(0, len(schema_info), _BATCH_SIZE):
            batch = schema_info[batch_start:batch_start + _BATCH_SIZE]
            prompt = _build_description_prompt(batch)
            try:
                response = llm_client.invoke(prompt)
                descriptions = _parse_description_response(response.content, len(batch))
            except Exception:
                logger.exception('LLM description generation failed for batch starting at %d.', batch_start)
                descriptions = [''] * len(batch)
            for col_info, desc in zip(batch, descriptions):
                enriched.append({**col_info, 'description': desc})
        logger.info('Generated descriptions for %d columns.', len(enriched))
        return enriched

    @staticmethod
    def store_schema(project_id: uuid.UUID, schema_with_descriptions: list[dict[str, Any]], embedder: Any, session: Session) -> None:
        texts = [f"{col['table_name']}.{col['column_name']} ({col['data_type']}): {col.get('description', '')}" for col in schema_with_descriptions]
        embeddings = embedder.embed_documents(texts)
        records = [SchemaMetadata(project_id=project_id, table_name=col['table_name'], column_name=col['column_name'], data_type=col['data_type'], is_nullable=col['is_nullable'], is_primary_key=col['is_primary_key'], description=col.get('description'), embedding=emb) for col, emb in zip(schema_with_descriptions, embeddings)]
        session.bulk_save_objects(records)
        session.commit()
        logger.info('Stored %d schema metadata records for project %s.', len(records), project_id)

    @staticmethod
    def get_schema_text(project_id: uuid.UUID, session: Session) -> str:
        rows = session.query(SchemaMetadata).filter(SchemaMetadata.project_id == project_id).order_by(SchemaMetadata.table_name, SchemaMetadata.column_name).all()
        if not rows:
            return '(no schema metadata found)'
        lines: list[str] = []
        current_table: str | None = None
        for row in rows:
            if row.table_name != current_table:
                if current_table is not None:
                    lines.append('')
                current_table = row.table_name
                lines.append(f'TABLE: {current_table}')
                lines.append('-' * (len(current_table) + 7))
            pk_marker = ' [PK]' if row.is_primary_key else ''
            nullable = ' NULL' if row.is_nullable else ' NOT NULL'
            desc = f'  -- {row.description}' if row.description else ''
            lines.append(f'  {row.column_name}  {row.data_type}{pk_marker}{nullable}{desc}')
        return '\n'.join(lines)

def _build_description_prompt(batch: list[dict[str, Any]]) -> str:
    column_lines = '\n'.join((f"{i + 1}. {c['table_name']}.{c['column_name']} ({c['data_type']}){(' [PK]' if c['is_primary_key'] else '')}{(' FK→' + c['foreign_key'] if c.get('foreign_key') else '')}" for i, c in enumerate(batch)))
    return f'You are a database documentation expert. For each column listed below, write a concise one-sentence description explaining what the column likely stores, considering its name, type, and any foreign key relationships.\n\nColumns:\n{column_lines}\n\nReturn ONLY the descriptions, one per line, numbered to match the input list. Do not include the column names in your output.'

def _parse_description_response(content: str, expected: int) -> list[str]:
    lines = [line.strip() for line in content.strip().splitlines() if line.strip()]
    descriptions: list[str] = []
    for line in lines:
        cleaned = line.lstrip('0123456789').lstrip('.)')
        descriptions.append(cleaned.strip())
    if len(descriptions) < expected:
        descriptions.extend([''] * (expected - len(descriptions)))
    return descriptions[:expected]