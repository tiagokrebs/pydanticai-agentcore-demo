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
from typing import Dict, Any, Optional

app = BedrockAgentCoreApp()

# Initialize Bedrock client and model
bedrock_client = boto3.client('bedrock-runtime', region_name=os.environ.get('AWS_REGION', 'us-east-1'))
model = BedrockConverseModel(
    'global.anthropic.claude-haiku-4-5-20251001-v1:0',
    provider=BedrockProvider(bedrock_client=bedrock_client)
)

# Initialize memory manager
memory_manager = MemorySessionManager(
    memory_id=os.environ.get('MEMORY_ID', 'my_agent_with_memory_mem-WNBN6X2YZS'),
    region_name=os.environ.get('AWS_REGION', 'us-east-1')
)

# Agent definition
dummy_agent = Agent(
    model=model,
    system_prompt="You are a helpful assistant that can perform calculations. Use the calculate tool for any math problems."
)

@dummy_agent.tool
def calculate(ctx: RunContext[str], expression: str):
    """Evaluate a mathematical expression."""
    print(f"Calculating: {expression}")
    try:
        result = eval(expression)
        return str(result)
    except Exception as e:
        return f"Error: {str(e)}"


@app.entrypoint
def pydantic_bedrock_claude_main(payload: Dict[str, Any], context: Optional[RequestContext] = None) -> str:
    """
    Invoke the agent with memory persistence using AWS AgentCore Memory SDK.
    """
    user_input = payload.get("prompt")
    session_id = context.session_id if context and context.session_id else payload.get("sessionId", "default-session")
    actor_id = payload.get("actorId", "default-user")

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
            # Note: get_last_k_turns returns role as string, not MessageRole enum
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
    result = dummy_agent.run_sync(user_input, message_history=message_history)

    # Save conversation turn to memory
    session.add_turns([
        ConversationalMessage(user_input, MessageRole.USER),
        ConversationalMessage(result.output, MessageRole.ASSISTANT)
    ])

    print(result.output)
    return result.output


if __name__ == "__main__":
    app.run()
