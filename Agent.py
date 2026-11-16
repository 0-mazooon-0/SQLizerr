import json
import os
import re
from typing import Any, Iterator, Optional

from dotenv import load_dotenv
load_dotenv()  # reads GOOGLE_API_KEY from .env

import pandas as pd
from sqlalchemy import inspect, text
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langchain.agents import create_agent, AgentState
from langchain.agents.middleware import before_agent
from langgraph.checkpoint.memory import InMemorySaver


# Valid Gemini model fallbacks
models = ["gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-2.5-flash"]

checkpointer = InMemorySaver()
CONFIG = {"configurable": {"thread_id": "test_thread"}}

system_prompt = """You are SQLizer, an expert SQL assistant that helps users query and understand their connected database using natural language.

Rules:
1. Always inspect the database schema first using `get_database_schema` if you do not already see the exact table and column names in the conversation or schema context.
2. Write clean, accurate SQL tailored to the connected database dialect.
3. Run read-only queries (`SELECT`, `WITH`, `SHOW`, `DESCRIBE`, `EXPLAIN`, `PRAGMA`) using `execute_sql_query` to verify your query works and return real results alongside the SQL query you ran.
4. Never invent table or column names. If a requested table or column does not exist, inspect the schema and explain what is available.
5. Never execute destructive or data-modifying SQL (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`).
"""


_ACTIVE_DB: dict[str, Any] = {
    "engine": None,
    "db_name": None,
    "schema_metadata": None,
}

_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|GRANT|REVOKE|ATTACH|DETACH)\b",
    re.IGNORECASE,
)


class Table:
    def __init__(self, name: str, csv_data: str, schema: str | None = None):
        self.name = name
        self.schema = schema
        self.csv_data = csv_data


class SQLAgentState(AgentState):
    schema_metadata: Optional[dict[str, Any]] = None
    db_name: Optional[str] = None


def set_active_database(engine, db_name: str | None = None, schema_metadata: dict | None = None):
    """Bind the active SQLAlchemy engine and extracted schema metadata for agent tools."""
    _ACTIVE_DB["engine"] = engine
    _ACTIVE_DB["db_name"] = db_name
    _ACTIVE_DB["schema_metadata"] = schema_metadata


def _resolve_engine():
    if _ACTIVE_DB["engine"] is not None:
        return _ACTIVE_DB["engine"]
    try:
        from Remote_DB import get_engine as get_remote_engine
        eng = get_remote_engine()
        if eng is not None:
            return eng
    except Exception:
        pass
    try:
        from Local_DB import get_engine as get_local_engine
        eng = get_local_engine()
        if eng is not None:
            return eng
    except Exception:
        pass
    raise RuntimeError("No active database connection. Please connect to a database first.")


def create_csv_tables(schema_metadata: dict, engine) -> list[Table]:
    """Export tables listed in schema_metadata to CSV files on disk and return Table objects."""
    csv_tables: list[Table] = []
    output_dir = "csv_tables"
    os.makedirs(output_dir, exist_ok=True)

    for table_name in schema_metadata.get("tables", {}):
        df = pd.read_sql_table(table_name, engine)
        csv_path = os.path.join(output_dir, f"{table_name}.csv")
        df.to_csv(csv_path, index=False)
        csv_text = df.to_csv(index=False)
        csv_tables.append(Table(name=table_name, csv_data=csv_text, schema=None))

    return csv_tables


def get_schema_metadata(
    inspector,
    engine,
    schema_name: str | None = None,
    return_raw_schema: bool = False,
):
    """Fetch schema metadata (tables, columns, primary keys, foreign keys) for the active database."""
    schema_metadata: dict[str, Any] = {
        "dialect": engine.dialect.name if engine is not None else "unknown",
        "tables": {},
    }
    schema = schema_name if schema_name else None
    tables = inspector.get_table_names(schema=schema)

    for table_name in tables:
        columns = [
            {
                "name": col["name"],
                "type": str(col["type"]),
                "is_nullable": col["nullable"],
                "default": str(col["default"]) if col["default"] is not None else None,
            }
            for col in inspector.get_columns(table_name, schema=schema)
        ]

        pk_constraint = inspector.get_pk_constraint(table_name, schema=schema)
        primary_key = pk_constraint.get("constrained_columns", [])

        foreign_keys = [
            {
                "column": fk["constrained_columns"][0] if fk["constrained_columns"] else None,
                "foreign_table": fk["referred_table"],
                "foreign_column": fk["referred_columns"][0] if fk["referred_columns"] else None,
            }
            for fk in inspector.get_foreign_keys(table_name, schema=schema)
        ]

        schema_metadata["tables"][table_name] = {
            "columns": columns,
            "primary_key": primary_key,
            "foreign_keys": foreign_keys,
        }

    _ACTIVE_DB["schema_metadata"] = schema_metadata

    if return_raw_schema:
        return [], schema_metadata

    return schema_metadata


@tool
def get_database_schema(schema_name: str | None = None) -> str:
    """Inspect the connected database and return all tables, columns, data types, primary keys, and foreign keys as JSON."""
    engine = _resolve_engine()
    inspector = inspect(engine)
    metadata = get_schema_metadata(inspector, engine, schema_name=schema_name, return_raw_schema=False)
    return json.dumps(metadata, indent=2, default=str)


@tool
def execute_sql_query(query: str) -> str:
    """Execute a read-only SQL query (SELECT, WITH, SHOW, DESCRIBE, EXPLAIN, PRAGMA) against the connected database and return up to 100 rows as JSON."""
    cleaned = (query or "").strip().rstrip(";")
    if not cleaned:
        return json.dumps({"error": "Empty SQL query."})

    if _FORBIDDEN_SQL.search(cleaned):
        return json.dumps({"error": "Only read-only queries are allowed. Data modification or DDL statements are blocked."})

    engine = _resolve_engine()
    try:
        with engine.connect() as conn:
            result = conn.execute(text(cleaned))
            if not result.returns_rows:
                return json.dumps({"rows": [], "row_count": 0})
            columns = list(result.keys())
            rows = result.fetchmany(100)
            records = [dict(zip(columns, row)) for row in rows]
            return json.dumps(
                {
                    "columns": columns,
                    "row_count": len(records),
                    "truncated": len(records) == 100,
                    "rows": records,
                },
                indent=2,
                default=str,
            )
    except Exception as exc:
        return json.dumps({"error": str(exc)})


@tool
def export_tables_to_csv(table_names: list[str] | None = None) -> str:
    """Export specified tables (or all tables if omitted) from the connected database into CSV files in the `csv_tables/` folder."""
    engine = _resolve_engine()
    inspector = inspect(engine)
    metadata = _ACTIVE_DB["schema_metadata"] or get_schema_metadata(inspector, engine)

    if table_names:
        filtered = {
            "tables": {t: metadata["tables"][t] for t in table_names if t in metadata["tables"]}
        }
    else:
        filtered = metadata

    exported = create_csv_tables(filtered, engine)
    return json.dumps(
        {
            "exported_count": len(exported),
            "files": [f"csv_tables/{t.name}.csv" for t in exported],
        },
        indent=2,
    )


@before_agent
def check_schema(state: SQLAgentState, runtime=None) -> dict[str, Any] | None:
    """Ensure schema metadata is populated in agent state before running."""
    if state.get("schema_metadata"):
        return None
    if _ACTIVE_DB["schema_metadata"]:
        return {
            "schema_metadata": _ACTIVE_DB["schema_metadata"],
            "db_name": _ACTIVE_DB["db_name"],
        }
    try:
        engine = _resolve_engine()
        inspector = inspect(engine)
        metadata = get_schema_metadata(inspector, engine)
        return {
            "schema_metadata": metadata,
            "db_name": _ACTIVE_DB["db_name"],
        }
    except Exception:
        return None


def _build_llm(model_name: str, temperature: float) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=model_name,
        temperature=temperature,
        streaming=True,
    )


small_llm = None
agent_llm = None
DATABASE_AGENT = None
_init_errors: list[str] = []

for _idx, _model in enumerate(models):
    try:
        agent_llm = _build_llm(_model, temperature=0.3)
        small_model = models[1] if len(models) > 1 and _idx == 0 else _model
        small_llm = _build_llm(small_model, temperature=0.4)
        DATABASE_AGENT = create_agent(
            agent_llm,
            system_prompt=system_prompt,
            tools=[get_database_schema, execute_sql_query, export_tables_to_csv],
            state_schema=SQLAgentState,
            middleware=[check_schema],
            checkpointer=checkpointer,
        )
        break
    except Exception as _err:
        _init_errors.append(f"{_model}: {_err}")

if DATABASE_AGENT is None:
    raise RuntimeError(
        "Failed to initialize DATABASE_AGENT (check GOOGLE_API_KEY in .env). Errors: "
        + "; ".join(_init_errors)
    )


def extract_chunk_text(chunk) -> str:
    """Extract only visible assistant text from an AIMessage or AIMessageChunk."""
    msg_type = getattr(chunk, "type", None)
    if msg_type not in ("ai", "AIMessageChunk"):
        return ""

    content = getattr(chunk, "content", None)
    if not content:
        return ""

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)

    return ""


def stream_agent(
    prompt_or_messages: str | list[dict[str, Any]],
    config: dict | None = None,
    schema_metadata: dict | None = None,
    db_name: str | None = None,
) -> Iterator[tuple[str, str]]:
    """
    Yield `(event_type, payload)` tuples in real time:
      - `("status", "Running SQL query…")` when a tool executes
      - `("text", "<token>")` for incremental assistant text chunks
    """
    run_config = config or CONFIG
    messages = (
        [{"role": "user", "content": prompt_or_messages}]
        if isinstance(prompt_or_messages, str)
        else prompt_or_messages
    )

    stream_events = DATABASE_AGENT.stream(
        {
            "messages": messages,
            "schema_metadata": schema_metadata if schema_metadata is not None else _ACTIVE_DB["schema_metadata"],
            "db_name": db_name if db_name is not None else _ACTIVE_DB["db_name"],
        },
        config=run_config,
        stream_mode="messages",
    )

    for chunk, _metadata in stream_events:
        tool_chunks = getattr(chunk, "tool_call_chunks", None)
        if tool_chunks:
            tool_name = next((tc.get("name") for tc in tool_chunks if tc.get("name")), None)
            if tool_name == "execute_sql_query":
                yield ("status", "Running SQL query…")
            elif tool_name == "get_database_schema":
                yield ("status", "Inspecting database schema…")
            elif tool_name == "export_tables_to_csv":
                yield ("status", "Exporting tables to CSV…")

        text_piece = extract_chunk_text(chunk)
        if text_piece:
            yield ("text", text_piece)


def call_agent(prompt: str, config: dict | None = None) -> str:
    """Invoke the SQL agent, stream the assistant's response to stdout in real time, and return the full reply."""
    collected: list[str] = []
    for event_type, payload in stream_agent(prompt, config=config):
        if event_type == "text":
            print(payload, end="", flush=True)
            collected.append(payload)
    print()
    return "".join(collected).strip()