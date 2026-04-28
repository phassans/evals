"""
Client factory — creates the Anthropic API client configured for Bedrock.

=== Why a separate module? ===

Both runner.py and grader.py (for llm_as_judge) need an API client.
Rather than creating separate clients in each module, we create one here
and pass it around. This ensures consistent configuration and makes it
easy to swap between direct Anthropic API and AWS Bedrock.

=== Bedrock vs Direct API ===

There are two ways to call Claude:

  1. DIRECT API (api.anthropic.com)
     - You get an API key from Anthropic (sk-ant-...)
     - Simple: client = Anthropic(api_key="sk-ant-...")
     - Model names: "claude-haiku-4-5-20251001"

  2. AWS BEDROCK
     - Claude is hosted on AWS infrastructure
     - You authenticate with AWS credentials
     - Model names have a different format: "us.anthropic.claude-haiku-4-5-20251001-v1:0"
     - Benefits: stays in your AWS VPC, consolidated billing, compliance

We use Bedrock here. The ABSK key is a Bedrock long-term API key — a single
token that authenticates directly with Bedrock, simpler than IAM credentials.
"""

import csv
from pathlib import Path

import anthropic


# Bedrock model IDs are different from direct API model IDs.
# This mapping lets the rest of the code use short friendly names.
BEDROCK_MODELS = {
    "haiku": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    "sonnet": "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
    "opus": "us.anthropic.claude-opus-4-6-v1",
}

# Default AWS region for Bedrock
DEFAULT_REGION = "us-east-1"


def read_api_key(csv_path: str) -> str:
    """
    Read the ABSK key from the Bedrock API key CSV file.

    The CSV has two columns: "API key name" and "API key".
    The API key starts with "ABSK" and is passed directly to the client —
    no decoding needed.
    """
    path = Path(csv_path)
    with open(path) as f:
        reader = csv.DictReader(f)
        row = next(reader)
    return row["API key"]


def create_client(
    csv_path: str,
    region: str = DEFAULT_REGION,
) -> anthropic.AnthropicBedrock:
    """
    Create a Bedrock-authenticated Anthropic client.

    This returns an AnthropicBedrock client that works identically to the
    regular Anthropic client — same .messages.create() API — but routes
    requests through AWS Bedrock instead of api.anthropic.com.

    The ABSK key is passed via the api_key parameter, which handles
    Bedrock long-term API key authentication directly.
    """
    api_key = read_api_key(csv_path)

    return anthropic.AnthropicBedrock(
        api_key=api_key,
        aws_region=region,
    )


def resolve_model(model_name: str) -> str:
    """
    Resolve a friendly model name to a Bedrock model ID.

    Lets you type "--model haiku" instead of the full
    "us.anthropic.claude-haiku-4-5-20251001-v1:0".
    Also passes through full model IDs unchanged.
    """
    return BEDROCK_MODELS.get(model_name, model_name)


# ---------------------------------------------------------------------------
# Cost calculation
# ---------------------------------------------------------------------------

# AWS Bedrock pricing per 1,000 tokens (as of early 2026).
# Source: https://aws.amazon.com/bedrock/pricing/
#
# Why track cost?
#   - An eval of 1000 questions on Sonnet costs real money (~$10-20)
#   - Comparing models on accuracy alone is incomplete — you need accuracy PER DOLLAR
#   - A model that's 5% more accurate but 15x more expensive might not be worth it
#
# Prices are per 1,000 tokens. We store them this way because that's how
# AWS bills (and how most pricing pages display them).
BEDROCK_PRICING = {
    # Haiku 4.5: very cheap — the "default" model for high-volume use cases
    "us.anthropic.claude-haiku-4-5-20251001-v1:0": {
        "input_per_1k": 0.001,     # $0.001 per 1K input tokens ($1/M)
        "output_per_1k": 0.005,    # $0.005 per 1K output tokens ($5/M)
    },
    # Sonnet 3.7: mid-tier — smarter, used for complex tasks
    "us.anthropic.claude-3-7-sonnet-20250219-v1:0": {
        "input_per_1k": 0.003,     # $0.003 per 1K input tokens ($3/M)
        "output_per_1k": 0.015,    # $0.015 per 1K output tokens ($15/M)
    },
    # Opus 4.6: top-tier — most capable, highest cost
    "us.anthropic.claude-opus-4-6-v1": {
        "input_per_1k": 0.015,     # $0.015 per 1K input tokens ($15/M)
        "output_per_1k": 0.075,    # $0.075 per 1K output tokens ($75/M)
    },
}


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """
    Calculate the dollar cost for a given number of tokens.

    Returns 0.0 if the model isn't in our pricing table (we don't want
    cost calculation failures to break the eval).

    The formula:
        cost = (input_tokens / 1000 * input_price) + (output_tokens / 1000 * output_price)
    """
    pricing = BEDROCK_PRICING.get(model)
    if not pricing:
        return 0.0

    input_cost = (input_tokens / 1000) * pricing["input_per_1k"]
    output_cost = (output_tokens / 1000) * pricing["output_per_1k"]
    return input_cost + output_cost
