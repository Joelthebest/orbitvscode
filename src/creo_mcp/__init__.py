"""Creo MCP connector.

An MCP (Model Context Protocol) server that lets an AI assistant such as
Claude drive PTC Creo Parametric to create part drawings.

The server talks to Creo through the open-source CREOSON server
(https://www.creoson.com) using the ``creopyson`` client library, so Creo
itself must be running with CREOSON started alongside it.
"""

__version__ = "0.1.0"
