
from mcp_server.security.authorization_store import (
    InMemoryAuthorizationStore,
)

# Shared authorization store for local development.
authorization_store = InMemoryAuthorizationStore()
