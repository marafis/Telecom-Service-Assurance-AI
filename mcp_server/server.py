
from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings

from security.jwt_verifier import (
    LocalJWTVerifier,
    EXPECTED_ISSUER,
    EXPECTED_AUDIENCE,
    REQUIRED_SCOPE,
)

from mcp_server.tools.customer import register_customer_tools
from mcp_server.tools.incident import register_incident_tools
from mcp_server.tools.network import register_network_tools
from mcp_server.tools.subscription import register_subscription_tools
from mcp_server.tools.knowledge import register_knowledge_tools

# Configure local MCP resource-server authentication
auth_settings = AuthSettings(
    issuer_url=EXPECTED_ISSUER,
    resource_server_url=EXPECTED_AUDIENCE,
    required_scopes=[REQUIRED_SCOPE],
    validate_token_resource=True,
)


# Initialize MCP server with JWT authentication
# Initialize MCP server with JWT authentication
mcp = MCPServer(
    "Telecom Service Assurance",
    instructions=(
        "Provides read-only access to synthetic telecom operational data "
        "and authorized telecom knowledge documents."
    ),
    token_verifier=LocalJWTVerifier(),
    auth=auth_settings,
)

# Register business capabilities
register_customer_tools(mcp)
register_subscription_tools(mcp)
register_network_tools(mcp)
register_incident_tools(mcp)
register_knowledge_tools(mcp)

# Expose MCP as an HTTP ASGI application
app = mcp.streamable_http_app(
    streamable_http_path="/mcp",
    json_response=True,
)
