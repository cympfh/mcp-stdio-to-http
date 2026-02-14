#!/usr/bin/env python3
"""
MCP stdio-to-HTTP bridge server.

This server wraps a stdio-based MCP server and exposes it over HTTP.
"""
import asyncio
import argparse
import json
import logging
import sys
from typing import Optional
from aiohttp import web
import aiohttp

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MCPBridge:
    """Bridge between HTTP and stdio-based MCP server."""

    def __init__(self, command: list[str], timeout: float = 30.0):
        self.command = command
        self.process: Optional[asyncio.subprocess.Process] = None
        self.write_lock = asyncio.Lock()
        self.timeout = timeout
        self.initialized = False

    async def start(self):
        """Start the stdio MCP server subprocess."""
        logger.info(f"Starting MCP server: {' '.join(self.command)}")
        self.process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        # Start stderr reader
        asyncio.create_task(self._read_stderr())
        logger.info("MCP server started")

    async def _read_stderr(self):
        """Read and log stderr from the subprocess."""
        if not self.process or not self.process.stderr:
            return

        while True:
            line = await self.process.stderr.readline()
            if not line:
                break
            logger.info(f"MCP stderr: {line.decode().strip()}")

    async def stop(self):
        """Stop the stdio MCP server subprocess."""
        if self.process:
            logger.info("Stopping MCP server")
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning("MCP server did not terminate, killing")
                self.process.kill()
                await self.process.wait()
            logger.info("MCP server stopped")

    async def send_message(self, message: dict) -> dict:
        """
        Send a JSON-RPC message to the stdio MCP server and receive response.

        Args:
            message: JSON-RPC message dict

        Returns:
            JSON-RPC response dict
        """
        if not self.process or not self.process.stdin or not self.process.stdout:
            raise RuntimeError("MCP server not running")

        # Track initialization
        method = message.get('method', '')
        if method == 'initialize':
            self.initialized = False

        # Serialize message
        message_json = json.dumps(message)
        message_bytes = message_json.encode('utf-8') + b'\n'

        async with self.write_lock:
            # Write to stdin
            logger.debug(f"Sending to MCP: {message_json}")
            self.process.stdin.write(message_bytes)
            await self.process.stdin.drain()

            # Notifications don't have responses
            if 'id' not in message:
                logger.debug("Notification sent (no response expected)")
                if method == 'notifications/initialized':
                    self.initialized = True
                return {'jsonrpc': '2.0', 'result': None}

            # Read response from stdout with timeout
            try:
                response_line = await asyncio.wait_for(
                    self.process.stdout.readline(),
                    timeout=self.timeout
                )
            except asyncio.TimeoutError:
                logger.error(f"Timeout waiting for MCP response (method: {method})")
                raise RuntimeError(f"MCP server timeout after {self.timeout}s")

        if not response_line:
            raise RuntimeError("MCP server closed connection")

        response_json = response_line.decode('utf-8').strip()
        logger.debug(f"Received from MCP: {response_json}")

        try:
            response = json.loads(response_json)

            # Mark as initialized after successful initialize response
            if method == 'initialize' and 'result' in response:
                logger.info("MCP server initialized successfully")

            return response
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse MCP response: {response_json}")
            raise RuntimeError(f"Invalid JSON response from MCP server: {e}")


class MCPHTTPServer:
    """HTTP server for MCP bridge."""

    def __init__(self, bridge: MCPBridge, host: str, port: int):
        self.bridge = bridge
        self.host = host
        self.port = port
        self.app = web.Application()
        self._setup_routes()

    def _setup_routes(self):
        """Setup HTTP routes."""
        self.app.router.add_post('/mcp', self.handle_mcp_request)
        self.app.router.add_get('/health', self.handle_health)

    async def handle_health(self, request: web.Request) -> web.Response:
        """Health check endpoint."""
        return web.json_response({'status': 'ok'})

    async def handle_mcp_request(self, request: web.Request) -> web.Response:
        """
        Handle MCP JSON-RPC request.

        Expects JSON-RPC 2.0 message in request body.
        """
        try:
            # Parse request body
            message = await request.json()

            # Validate basic JSON-RPC structure
            if 'jsonrpc' not in message or message['jsonrpc'] != '2.0':
                return web.json_response(
                    {
                        'jsonrpc': '2.0',
                        'error': {
                            'code': -32600,
                            'message': 'Invalid Request: missing or invalid jsonrpc field'
                        },
                        'id': message.get('id')
                    },
                    status=400
                )

            method = message.get('method', '')

            # Check initialization status (skip for initialize and notifications)
            if (method not in ['initialize', 'notifications/initialized'] and
                not method.startswith('notifications/') and
                not self.bridge.initialized):
                return web.json_response(
                    {
                        'jsonrpc': '2.0',
                        'error': {
                            'code': -32002,
                            'message': 'Server not initialized. Call initialize first.'
                        },
                        'id': message.get('id')
                    },
                    status=400
                )

            # Forward to MCP server
            response = await self.bridge.send_message(message)

            return web.json_response(response)

        except json.JSONDecodeError:
            return web.json_response(
                {
                    'jsonrpc': '2.0',
                    'error': {
                        'code': -32700,
                        'message': 'Parse error: invalid JSON'
                    },
                    'id': None
                },
                status=400
            )
        except Exception as e:
            logger.exception("Error handling MCP request")
            return web.json_response(
                {
                    'jsonrpc': '2.0',
                    'error': {
                        'code': -32603,
                        'message': f'Internal error: {str(e)}'
                    },
                    'id': None
                },
                status=500
            )

    async def start(self):
        """Start the HTTP server."""
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        logger.info(f"HTTP server listening on http://{self.host}:{self.port}")
        logger.info(f"MCP endpoint: http://{self.host}:{self.port}/mcp")
        logger.info(f"Health check: http://{self.host}:{self.port}/health")


async def main_async(args: argparse.Namespace):
    """Async main function."""
    # Create bridge
    bridge = MCPBridge(args.command, timeout=args.timeout)

    # Start MCP server
    await bridge.start()

    try:
        # Start HTTP server
        server = MCPHTTPServer(bridge, args.listen, args.port)
        await server.start()

        # Run forever
        logger.info("Server running, press Ctrl+C to stop")
        await asyncio.Event().wait()

    finally:
        # Cleanup
        await bridge.stop()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='MCP stdio-to-HTTP bridge server',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run with grok-mcp-server
  %(prog)s --listen 0.0.0.0 --port 8080 -- uvx git+https://github.com/cympfh/grok-mcp-server

  # Run with local MCP server
  %(prog)s --port 8080 -- python my_mcp_server.py
        """
    )

    parser.add_argument(
        '--listen',
        default='127.0.0.1',
        help='Host to listen on (default: 127.0.0.1)'
    )

    parser.add_argument(
        '--port',
        type=int,
        default=8080,
        help='Port to listen on (default: 8080)'
    )

    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )

    parser.add_argument(
        '--timeout',
        type=float,
        default=30.0,
        help='Timeout for MCP server responses in seconds (default: 30.0)'
    )

    parser.add_argument(
        'command',
        nargs='+',
        help='Command to run the stdio MCP server'
    )

    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        asyncio.run(main_async(args))
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        sys.exit(0)


if __name__ == '__main__':
    main()
