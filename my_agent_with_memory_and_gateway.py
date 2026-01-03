from pydantic_ai.agent import Agent, RunContext
from pydantic_ai.messages import ModelRequest, ModelResponse, UserPromptPart, TextPart
from bedrock_agentcore import BedrockAgentCoreApp
from bedrock_agentcore.runtime.context import RequestContext
from bedrock_agentcore.memory import MemorySessionManager
from bedrock_agentcore.memory.constants import ConversationalMessage, MessageRole
from pydantic_ai.models.bedrock import BedrockConverseModel
from pydantic_ai.providers.bedrock import BedrockProvider

import os
import boto3
import httpx
from typing import Dict, Any, Optional
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

app = BedrockAgentCoreApp()

# Initialize Bedrock client and model
bedrock_client = boto3.client('bedrock-runtime', region_name=os.environ.get('AWS_REGION', 'us-west-2'))
model = BedrockConverseModel(
    'global.anthropic.claude-haiku-4-5-20251001-v1:0',
    provider=BedrockProvider(bedrock_client=bedrock_client)
)

# Initialize memory manager
memory_manager = MemorySessionManager(
    memory_id=os.environ.get('MEMORY_ID', 'my_agent_with_memory_and_gateway_mem-R81s8yE7Zo'),
    region_name=os.environ.get('AWS_REGION', 'us-west-2')
)

# Gateway configuration
GATEWAY_URL = os.getenv("GATEWAY_URL", "")
USER_POOL_ID = os.getenv("USER_POOL_ID", "")
CLIENT_ID = os.getenv("CLIENT_ID", "")
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "")

def get_cognito_token():
    """Get OAuth2 token from Cognito using client credentials flow"""
    token_url = "https://agentcore-c8c43165.auth.us-west-2.amazoncognito.com/oauth2/token"

    response = httpx.post(
        token_url,
        data=f"grant_type=client_credentials&client_id={CLIENT_ID}&client_secret={CLIENT_SECRET}",
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    response.raise_for_status()
    return response.json()["access_token"]

def create_mcp_tool_wrapper(tool_name: str, tool_schema: dict):
    """Create a PydanticAI tool wrapper for an MCP tool"""
    async def tool_wrapper(ctx: RunContext[str], **kwargs) -> str:
        """Dynamically created wrapper for MCP tool"""
        token = get_cognito_token()
        http_client = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"}
        )

        async with streamable_http_client(GATEWAY_URL, http_client=http_client) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=kwargs)
                return str(result.content)

    tool_wrapper.__name__ = tool_name
    tool_wrapper.__doc__ = tool_schema.get('description', f'MCP tool: {tool_name}')
    return tool_wrapper

# Define calculate tool function
def calculate(ctx: RunContext[str], expression: str):
    """Evaluate a mathematical expression."""
    print(f"Calculating: {expression}")
    try:
        result = eval(expression)
        return str(result)
    except Exception as e:
        return f"Error: {str(e)}"


@app.entrypoint
async def pydantic_bedrock_claude_main(payload: Dict[str, Any], context: Optional[RequestContext] = None) -> str:
    """
    Invoke the agent with memory persistence and Gateway MCP tools.
    """
    user_input = payload.get("prompt")
    session_id = context.session_id if context and context.session_id else payload.get("sessionId", "default-session")
    actor_id = payload.get("actorId", "default-user")

    # Get MCP tools from Gateway
    token = get_cognito_token()
    http_client = httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"})

    async with streamable_http_client(GATEWAY_URL, http_client=http_client) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_list = await session.list_tools()
            print(f"Fetched {len(tools_list.tools)} MCP tools from Gateway")

            # Create tool wrappers for MCP tools
            all_tools = [calculate]
            for tool in tools_list.tools:
                mcp_tool_wrapper = create_mcp_tool_wrapper(tool.name, tool.model_dump())
                all_tools.append(mcp_tool_wrapper)
                print(f"  - Registered MCP tool: {tool.name}")

    # Create agent with local and MCP tools
    agent_with_tools = Agent(
        model=model,
        system_prompt="You are a helpful assistant that can perform calculations and access external tools. Use the calculate tool for any math problems.",
        tools=all_tools
    )

    # Get or create memory session
    session = memory_manager.create_memory_session(
        actor_id=actor_id,
        session_id=session_id
    )

    # Retrieve conversation history from memory
    history = session.get_last_k_turns(k=10)
    print(f"Retrieved {len(history)} turns from memory")

    # Convert AgentCore memory format to PydanticAI message format
    message_history = []
    for turn in history:
        for msg in turn:
            print(f"  - {msg.role}: {msg.content.get('text', '')}")
            if msg.role == 'USER':
                message_history.append(
                    ModelRequest(parts=[UserPromptPart(msg.content.get('text', ''))])
                )
            elif msg.role == 'ASSISTANT':
                message_history.append(
                    ModelResponse(parts=[TextPart(content=msg.content.get('text', ''))])
                )

    print(f"Built message_history with {len(message_history)} messages")

    # Run agent with conversation history
    result = await agent_with_tools.run(user_input, message_history=message_history)

    # Save conversation turn to memory
    session.add_turns([
        ConversationalMessage(user_input, MessageRole.USER),
        ConversationalMessage(result.output, MessageRole.ASSISTANT)
    ])

    print(result.output)
    return result.output


if __name__ == "__main__":
    app.run()
