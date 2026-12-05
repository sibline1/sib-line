import asyncio
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from sibline.core import genesis, mine_block, new_wallet, validate_chain
from sibline.node import NETWORK_ID, PROTOCOL_VERSION, Node


class NodeProtocolTests(unittest.TestCase):
    def test_accepts_valid_longer_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chain_file = root / "chain.json"
            mempool_file = root / "mempool.json"
            local = [genesis()]
            from sibline.core import save_json
            save_json(chain_file, local)
            miner, _ = new_wallet()
            candidate = local + [mine_block(local, [], miner)]
            node = Node(chain_file=chain_file, mempool_file=mempool_file)
            asyncio.run(node._handle_message({"type": "chain", "blocks": candidate}, None))
            self.assertEqual(len(node.chain()), 2)
            self.assertTrue(validate_chain(node.chain())[0])

    def test_rejects_wrong_network_handshake(self):
        node = Node()
        with self.assertRaises(ValueError):
            asyncio.run(node._handle_message({
                "type": "hello", "network": "wrong-network",
                "version": PROTOCOL_VERSION,
            }, None))

    def test_rejects_unknown_protocol_version(self):
        node = Node()
        with self.assertRaises(ValueError):
            asyncio.run(node._handle_message({
                "type": "hello", "network": NETWORK_ID,
                "version": PROTOCOL_VERSION + 1,
            }, None))

    def test_rejects_invalid_chain(self):
        node = Node()
        with self.assertRaises(ValueError):
            asyncio.run(node._handle_message({
                "type": "chain", "blocks": [{"height": 0}],
            }, None))

    def test_requires_handshake_before_accepting_peer_chain(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                chain_file = root / "chain.json"
                mempool_file = root / "mempool.json"
                local = [genesis()]
                from sibline.core import save_json
                save_json(chain_file, local)
                node = Node(chain_file=chain_file, mempool_file=mempool_file)
                miner, _ = new_wallet()
                candidate = local + [mine_block(local, [], miner)]
                server = await asyncio.start_server(node._handle_peer, "127.0.0.1", 0)
                port = server.sockets[0].getsockname()[1]
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                await reader.readline()  # server hello
                await reader.readline()  # server chain
                writer.write((json.dumps({"type": "chain", "blocks": candidate}) + "\n").encode())
                await writer.drain()
                await reader.read()
                writer.close()
                await writer.wait_closed()
                server.close()
                await server.wait_closed()
                self.assertEqual(len(node.chain()), 1)

        import json
        asyncio.run(scenario())


    def test_rejects_transaction_when_mempool_limit_is_reached(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                chain_file = root / "chain.json"
                mempool_file = root / "mempool.json"
                sender, private = new_wallet()
                recipient, _ = new_wallet()
                chain = [genesis()]
                chain.append(mine_block(chain, [], sender))
                from sibline.core import save_json, create_signed_transaction
                save_json(chain_file, chain)
                tx1 = create_signed_transaction(private, recipient, 1, 0)
                tx2 = create_signed_transaction(private, recipient, 1, 0)
                node = Node(chain_file=chain_file, mempool_file=mempool_file)
                with patch("sibline.node.MAX_MEMPOOL_TRANSACTIONS", 1):
                    await node._handle_message({"type": "transaction", "transaction": tx1}, None)
                    with self.assertRaises(ValueError):
                        await node._handle_message({"type": "transaction", "transaction": tx2}, None)
                self.assertEqual(len(node.mempool()), 1)
        asyncio.run(scenario())

    def test_rejects_transaction_when_mempool_byte_limit_is_reached(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                chain_file = root / "chain.json"
                mempool_file = root / "mempool.json"
                sender, private = new_wallet()
                recipient, _ = new_wallet()
                chain = [genesis()]
                chain.append(mine_block(chain, [], sender))
                from sibline.core import save_json, create_signed_transaction, canonical
                save_json(chain_file, chain)
                tx = create_signed_transaction(private, recipient, 1, 0)
                node = Node(chain_file=chain_file, mempool_file=mempool_file)
                with patch("sibline.node.MAX_MEMPOOL_BYTES", len(canonical([tx])) - 1):
                    with self.assertRaises(ValueError):
                        await node._handle_message({"type": "transaction", "transaction": tx}, None)
                self.assertEqual(node.mempool(), [])
        asyncio.run(scenario())


    def test_concurrent_transactions_cannot_overspend_mempool_balance(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                chain_file = root / "chain.json"
                mempool_file = root / "mempool.json"
                sender, private = new_wallet()
                recipient_a, _ = new_wallet()
                recipient_b, _ = new_wallet()
                chain = [genesis()]
                chain.append(mine_block(chain, [], sender))
                from sibline.core import save_json, create_signed_transaction
                save_json(chain_file, chain)
                tx_a = create_signed_transaction(private, recipient_a, 30 * 100_000_000, 0)
                tx_b = create_signed_transaction(private, recipient_b, 30 * 100_000_000, 0)
                node = Node(chain_file=chain_file, mempool_file=mempool_file)
                results = await asyncio.gather(
                    node._handle_message({"type": "transaction", "transaction": tx_a}, None),
                    node._handle_message({"type": "transaction", "transaction": tx_b}, None),
                    return_exceptions=True,
                )
                self.assertEqual(sum(result is None for result in results), 1)
                self.assertEqual(len(node.mempool()), 1)
        asyncio.run(scenario())

if __name__ == "__main__":
    unittest.main()
