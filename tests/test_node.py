import asyncio
import tempfile
import unittest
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
                writer.write((json.dumps({"type": "chain", "blocks": candidate}) + "\\n").encode())
                await writer.drain()
                await reader.read()
                writer.close()
                await writer.wait_closed()
                server.close()
                await server.wait_closed()
                self.assertEqual(len(node.chain()), 1)

        import json
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
