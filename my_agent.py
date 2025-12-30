from pydantic_ai.agent import Agent, RunContext

from datetime import datetime
import json
import os
import boto3
from bedrock_agentcore import BedrockAgentCoreApp
from pydantic_ai.models.bedrock import BedrockConverseModel
from pydantic_ai.providers.bedrock import BedrockProvider

app = BedrockAgentCoreApp()

bedrock_client = boto3.client('bedrock-runtime', region_name=os.environ.get('AWS_REGION', 'us-east-1'))
model = BedrockConverseModel(
    'global.anthropic.claude-haiku-4-5-20251001-v1:0',
    provider=BedrockProvider(bedrock_client=bedrock_client)
)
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
def pydantic_bedrock_claude_main(payload):
  """
   Invoke the agent with a payload
  """
  user_input = payload.get("prompt")
  result = dummy_agent.run_sync(user_input)
  print(result.output)
  return result.output


if __name__ == "__main__":
    app.run()
