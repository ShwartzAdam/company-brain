import os
import sys
from pathlib import Path

os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server import retrieval  # noqa: E402
from server.server import mcp  # noqa: E402

retrieval.search = lambda *a, **k: [{"source": "documents/it_kb/webex_login.md", "text": "Check the license.", "section": "s",
                                     "audience": "all", "score": 1.0}]
mcp.run(transport="streamable-http")
