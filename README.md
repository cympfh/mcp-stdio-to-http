# MCP stdio-to-HTTP Bridge

This project provides an HTTP bridge for stdio-based MCP (Model Context Protocol) servers.

## Overview

Many MCP servers communicate via stdio (standard input/output). This bridge allows you to expose such servers over HTTP, making them accessible via HTTP/REST API.

## Installation

```bash
# Install dependencies
uv pip install -e .

# Or install directly
uv pip install aiohttp
```

## Usage

### Basic Usage

```bash
./mcp_server.py --listen 0.0.0.0 --port 8080 -- uvx git+https://github.com/cympfh/grok-mcp-server
```

### With installed script

After installation:

```bash
mcp-stdio-to-http --listen 0.0.0.0 --port 8080 -- uvx git+https://github.com/cympfh/grok-mcp-server
```

### Options

- `--listen HOST`: Host to listen on (default: 127.0.0.1)
- `--port PORT`: Port to listen on (default: 8080)
- `--debug`: Enable debug logging

## API Endpoints

### POST /mcp

Send JSON-RPC 2.0 requests to the MCP server.

**Request:**
```json
{
  "jsonrpc": "2.0",
  "method": "initialize",
  "params": {},
  "id": 1
}
```

**Response:**
```json
{
  "jsonrpc": "2.0",
  "result": { ... },
  "id": 1
}
```

### GET /health

Health check endpoint.

**Response:**
```json
{
  "status": "ok"
}
```

## How It Works

1. The bridge starts a subprocess running the specified MCP server command
2. An HTTP server listens for incoming JSON-RPC requests
3. Requests are forwarded to the MCP server via stdin
4. Responses from stdout are returned as HTTP responses

## Architecture

```
┌─────────────┐      HTTP        ┌──────────────┐      stdio       ┌─────────────┐
│   Client    │ ───────────────> │    Bridge    │ ───────────────> │ MCP Server  │
│             │ <─────────────── │              │ <─────────────── │  (stdio)    │
└─────────────┘    JSON-RPC      └──────────────┘    JSON-RPC      └─────────────┘
```

## Examples

### Using curl

```bash
# Initialize the MCP server
curl -X POST http://localhost:8080/mcp \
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
  }'

# Call a tool
curl -X POST http://localhost:8080/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "your-tool-name",
      "arguments": {}
    },
    "id": 2
  }'
```

## License

MIT
