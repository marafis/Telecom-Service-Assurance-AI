from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MCP_SERVER_URL = "http://127.0.0.1:8001/mcp"
KNOWLEDGE_DIRECTORY = PROJECT_ROOT / "data" / "knowledge"
KNOWLEDGE_DATABASE_PATH = (
    PROJECT_ROOT / "data" / "rag" / "knowledge.db"
)
