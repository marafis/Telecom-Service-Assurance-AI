
import asyncio

from mcp import Client
from mcp_server.server import mcp


async def main():

    async with Client(mcp) as client:

        # Discover available tools
        tools = await client.list_tools()

        print("Available MCP tools:")
        for tool in tools.tools:
            print(f"- {tool.name}: {tool.description}")

        # Invoke customer lookup
        result = await client.call_tool(
            "get_customer",
            {"customer_id": "CUST-999"}
        )

        print("\nCustomer lookup result:")
        for content in result.content:
            if hasattr(content, "text"):
                print(content.text)


if __name__ == "__main__":
    asyncio.run(main())
