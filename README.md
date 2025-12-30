# PydanticAI AgentCore Demo

## Deploy to AWS (Simple Agent)

### Option 1: Python Runtime
```bash
uv run agentcore configure -e my_agent.py
uv run agentcore launch
uv run agentcore invoke '{"prompt": "what is 40 plus 4?"}'
```

### Option 2: Docker (auto-generated)
Will create a `Dockerfile` inside `.bedrock_agentcore`
```bash
uv run agentcore configure -e my_agent.py
# Edit .bedrock_agentcore.yaml: deployment_type: container
uv run agentcore launch
uv run agentcore invoke '{"prompt": "what is 40 plus 4?"}'
```

### Option 3: Docker (custom Dockerfile)
If a `Dockerfile` is present on the root directory, it will use it. But, to make sure delete the `Dockerfile` inside `.bedrock_agentcore` created by the configure command. 
```bash
uv run agentcore configure -e my_agent.py
# Edit .bedrock_agentcore.yaml: deployment_type: container
# Create Dockerfile at project root
uv run agentcore launch
uv run agentcore invoke '{"prompt": "what is 40 plus 4?"}'
```

## Test Locally

### Direct Python
```bash
# Run agent
uv run python my_agent.py

# Test in another terminal
curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"prompt": "what is 40 plus 4?"}'
```

### With Docker
```bash
docker build -t my-agent .

# need to mount the AWS credentials directory for credentials
docker run -p 8080:8080 \
  -v ~/.aws:/home/agentuser/.aws:ro \
  -e AWS_REGION=us-east-1 \
  my-agent

# Test in another terminal
curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"prompt": "what is 40 plus 4?"}'
```

## Agent with Memory (PydanticAI + AWS AgentCore Memory)

`my_agent_with_memory.py` demonstrates how to integrate conversation memory with non-Strands agents (like PydanticAI) using AWS Bedrock AgentCore Memory SDK.

### Why Manual Memory Integration?

AWS AgentCore provides built-in memory for Strands agents, but other frameworks (PydanticAI, LangChain, CrewAI, etc.) need manual integration:

1. **Framework-specific message formats**: Each framework has its own message structure. PydanticAI uses `ModelRequest`/`ModelResponse`, while AgentCore uses `ConversationalMessage`.
2. **No automatic history loading**: Non-Strands agents don't automatically load conversation history from AgentCore memory.
3. **Session management**: You must explicitly retrieve and pass conversation history to the agent's run method.

### How It Works

```python
# 1. Retrieve conversation history from AgentCore
history = session.get_last_k_turns(k=10)

# 2. Convert AgentCore format to PydanticAI format
message_history = []
for turn in history:
    for msg in turn:
        if msg.role == 'USER':
            message_history.append(ModelRequest(...))
        elif msg.role == 'ASSISTANT':
            message_history.append(ModelResponse(...))

# 3. Pass history to agent
result = agent.run_sync(user_input, message_history=message_history)

# 4. Save new turn back to AgentCore
session.add_turns([
    ConversationalMessage(user_input, MessageRole.USER),
    ConversationalMessage(result.output, MessageRole.ASSISTANT)
])
```

### Deploy

```bash
uv run agentcore configure -e my_agent_with_memory.py
uv run agentcore launch
uv run agentcore invoke '{"prompt": "what is 40 plus 4?"}'
uv run agentcore invoke '{"prompt": "times 2?"}'  # Remembers previous answer: 88
```