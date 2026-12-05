"""Small asyncio TCP peer protocol for the SIB development network.

This protocol is intentionally unauthenticated and is NOT suitable for mainnet.
Only connect to peers you trust while testing.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from .core import (
    CHAIN_FILE, MEMPOOL_FILE, canonical, load_json, save_json, transaction_id,
    validate_chain, validate_transaction, state_at,
)

PROTOCOL_VERSION = 1
NETWORK_ID = "sibline-devnet-v1"
MAX_MESSAGE_BYTES = 2 * 1024 * 1024
MAX_CHAIN_BLOCKS = 100_000
MAX_MEMPOOL_TRANSACTIONS = 10_000
MAX_MEMPOOL_BYTES = 10 * 1024 * 1024
log = logging.getLogger("sibline.node")


class Node:
    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 18444,
        peers: list[str] | None = None,
        chain_file: Path = CHAIN_FILE,
        mempool_file: Path = MEMPOOL_FILE,
    ) -> None:
        self.host = host
        self.port = port
        self.peers = peers or []
        self.chain_file = Path(chain_file)
        self.mempool_file = Path(mempool_file)
        self._writers: set[asyncio.StreamWriter] = set()
        self._server: asyncio.AbstractServer | None = None
        self._chain_lock = asyncio.Lock()
        self._mempool_lock = asyncio.Lock()

    def chain(self) -> list[dict[str, Any]]:
        chain = load_json(self.chain_file, None)
        if chain is None:
            from .core import genesis
            chain = [genesis()]
            save_json(self.chain_file, chain)
        return chain

    def mempool(self) -> list[dict[str, Any]]:
        return load_json(self.mempool_file, [])

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._handle_peer, self.host, self.port, limit=MAX_MESSAGE_BYTES + 1
        )
        log.info("SIB node listening on %s:%s", self.host, self.port)
        for peer in self.peers:
            asyncio.create_task(self.connect_peer(peer))
        async with self._server:
            await self._server.serve_forever()

    async def connect_peer(self, address: str) -> None:
        try:
            host, port_text = address.rsplit(":", 1)
            reader, writer = await asyncio.open_connection(
                host, int(port_text), limit=MAX_MESSAGE_BYTES + 1
            )
            await self._session(reader, writer)
        except (OSError, ValueError, asyncio.TimeoutError) as exc:
            log.warning("Could not connect to peer %s: %s", address, exc)

    async def _send(self, writer: asyncio.StreamWriter, message: dict[str, Any]) -> None:
        payload = canonical(message)
        if len(payload) > MAX_MESSAGE_BYTES:
            raise ValueError("outbound message exceeds protocol limit")
        writer.write(payload + b"\n")
        await writer.drain()

    async def _handle_peer(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await self._session(reader, writer)

    async def _session(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._writers.add(writer)
        handshake_complete = False
        try:
            await self._send(writer, {
                "type": "hello", "network": NETWORK_ID, "version": PROTOCOL_VERSION
            })
            await self._send(writer, {"type": "chain", "blocks": self.chain()})
            while True:
                raw = await asyncio.wait_for(reader.readline(), timeout=30)
                if not raw:
                    break
                if len(raw) > MAX_MESSAGE_BYTES:
                    break
                try:
                    message = json.loads(raw)
                    if not handshake_complete:
                        if not isinstance(message, dict) or message.get("type") != "hello":
                            raise ValueError("peer handshake required before other messages")
                        await self._handle_message(message, writer)
                        handshake_complete = True
                        continue
                    await self._handle_message(message, writer)
                except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
                    log.warning("Rejected malformed peer message: %s", exc)
                    break
        except (ConnectionError, asyncio.CancelledError, asyncio.TimeoutError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def _handle_message(
        self, message: dict[str, Any], writer: asyncio.StreamWriter
    ) -> None:
        if not isinstance(message, dict):
            raise ValueError("message must be an object")
        kind = message.get("type")
        if kind == "hello":
            if message.get("network") != NETWORK_ID or message.get("version") != PROTOCOL_VERSION:
                raise ValueError("peer is on a different network or protocol version")
            return
        if kind == "get_chain":
            await self._send(writer, {"type": "chain", "blocks": self.chain()})
            return
        if kind == "chain":
            candidate = message.get("blocks")
            if not isinstance(candidate, list) or len(candidate) > MAX_CHAIN_BLOCKS:
                raise ValueError("invalid chain payload")
            valid, reason = validate_chain(candidate)
            if not valid:
                raise ValueError(f"invalid peer chain: {reason}")
            async with self._chain_lock:
                current = self.chain()
                if len(candidate) > len(current):
                    save_json(self.chain_file, candidate)
                    log.info("Accepted peer chain at height %s", len(candidate) - 1)
                    await self.broadcast({"type": "chain", "blocks": candidate}, exclude=writer)
            return
        if kind == "transaction":
            tx = message.get("transaction")
            if not isinstance(tx, dict):
                raise ValueError("invalid transaction")
            async with self._mempool_lock:
                chain = self.chain()
                balances, _ = state_at(chain)
                seen: set[str] = {
                    transaction_id(existing)
                    for block in chain[1:]
                    for existing in block["transactions"][1:]
                }
                pool = self.mempool()
                for existing in pool:
                    validate_transaction(existing, balances, seen)
                if not validate_transaction(tx, balances, seen):
                    raise ValueError("transaction failed signature or balance validation")
                if len(pool) >= MAX_MEMPOOL_TRANSACTIONS:
                    raise ValueError("mempool transaction limit reached")
                if len(canonical(pool + [tx])) > MAX_MEMPOOL_BYTES:
                    raise ValueError("mempool byte limit reached")
                pool.append(tx)
                save_json(self.mempool_file, pool)
            await self.broadcast(message, exclude=writer)
            return
        raise ValueError("unknown message type")

    async def broadcast(
        self, message: dict[str, Any], exclude: asyncio.StreamWriter | None = None
    ) -> None:
        stale: list[asyncio.StreamWriter] = []
        for peer in tuple(self._writers):
            if peer is exclude:
                continue
            try:
                await self._send(peer, message)
            except (OSError, ConnectionError, ValueError):
                stale.append(peer)
        for peer in stale:
            self._writers.discard(peer)
            peer.close()

    async def announce_transaction(self, tx: dict[str, Any]) -> None:
        await self.broadcast({"type": "transaction", "transaction": tx})

    async def announce_chain(self) -> None:
        await self.broadcast({"type": "chain", "blocks": self.chain()})
