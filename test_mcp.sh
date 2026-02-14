#!/bin/bash
# MCP HTTP Bridge Test Script

set -e

PORT=${PORT:-8082}
BASE_URL="http://localhost:${PORT}"

echo "=== MCP HTTP Bridge Test ==="
echo "Base URL: ${BASE_URL}"
echo ""

# Health check
echo "1. Health check..."
curl -s "${BASE_URL}/health" | jq .
echo ""

# Initialize
echo "2. Initialize MCP server..."
curl -s -X POST "${BASE_URL}/mcp" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "initialize",
    "params": {
      "protocolVersion": "2024-11-05",
      "capabilities": {},
      "clientInfo": {
        "name": "test-client",
        "version": "1.0.0"
      }
    },
    "id": 1
  }' | jq .
echo ""

# Send initialized notification
echo "3. Send initialized notification..."
curl -s -X POST "${BASE_URL}/mcp" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "notifications/initialized"
  }' | jq .
echo ""

# List tools
echo "4. List available tools..."
curl -s -X POST "${BASE_URL}/mcp" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/list",
    "params": {},
    "id": 2
  }' | jq .
echo ""

# Call a tool (example with ask_grok)
echo "5. Call ask_grok tool..."
curl -s -X POST "${BASE_URL}/mcp" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "ask_grok",
      "arguments": {
        "question": "世界でいちばん強くなりたい！"
      }
    },
    "id": 3
  }' | jq .
echo ""

echo "=== Test completed ==="
