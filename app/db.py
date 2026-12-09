import os
import json
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text
from app.models import Base, PipelineModel

DATABASE_URL = os.environ.get("PULSEBOARD_DB_PATH", "sqlite+aiosqlite:///./pulseboard.db")

engine = create_async_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

async def init_db():
    async with engine.begin() as conn:
        # Enable WAL mode & synchronous settings
        await conn.execute(text("PRAGMA journal_mode = WAL;"))
        await conn.execute(text("PRAGMA synchronous = NORMAL;"))
        await conn.execute(text("PRAGMA busy_timeout = 5000;"))
        
        # Create tables
        await conn.run_sync(Base.metadata.create_all)

    # Seed default pipeline if empty
    async with async_session_maker() as session:
        result = await session.execute(text("SELECT COUNT(*) FROM pipelines"))
        count = result.scalar()
        if count == 0:
            default_graph = {
                "nodes": [
                    {"id": "ingest", "label": "Data Ingestion", "type": "source", "status": "active", "x": 100, "y": 150},
                    {"id": "validate", "label": "Schema Validator", "type": "process", "status": "active", "x": 300, "y": 150},
                    {"id": "enrich", "label": "Enrichment Engine", "type": "transform", "status": "active", "x": 500, "y": 150},
                    {"id": "dispatch", "label": "Dispatch Sink", "type": "sink", "status": "active", "x": 700, "y": 150}
                ],
                "edges": [
                    {"source": "ingest", "target": "validate"},
                    {"source": "validate", "target": "enrich"},
                    {"source": "enrich", "target": "dispatch"}
                ]
            }
            seeded_pipeline = PipelineModel(
                name="Order Fulfillment DAG",
                description="Default core order processing pipeline with validation and enrichment stages.",
                graph_json=json.dumps(default_graph)
            )
            session.add(seeded_pipeline)
            await session.commit()

async def get_db():
    async with async_session_maker() as session:
        yield session