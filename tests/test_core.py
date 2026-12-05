import tempfile
import unittest
from pathlib import Path

from sibline.core import (
    COIN, HALVING_INTERVAL, INITIAL_REWARD, MAX_SUPPLY, canonical,
    genesis, mine_block, new_wallet, subsidy, validate_chain,
    create_signed_transaction, verify_transaction, state_at, sign_transaction,
)


class CoreTests(unittest.TestCase):
    def test_supply_schedule(self):
        self.assertEqual(subsidy(1), 50 * COIN)
        self.assertEqual(subsidy(HALVING_INTERVAL), 25 * COIN)
        self.assertEqual(subsidy(HALVING_INTERVAL * 2), 12 * COIN + COIN // 2)
        self.assertLessEqual(INITIAL_REWARD * HALVING_INTERVAL * 2, MAX_SUPPLY)

    def test_wallet_signature(self):
        address, private = new_wallet()
        _, recipient_private = new_wallet()
        recipient, _ = new_wallet()
        tx = create_signed_transaction(private, recipient, 2 * COIN, 100)
        self.assertEqual(tx["sender"], address)
        self.assertTrue(verify_transaction(tx))
        tx["amount"] += 1
        self.assertFalse(verify_transaction(tx))

    def test_mined_block_validates(self):
        _, private = new_wallet()
        miner, _ = new_wallet()
        chain = [genesis()]
        block = mine_block(chain, [], miner)
        chain.append(block)
        self.assertTrue(validate_chain(chain)[0])

    def test_fees_do_not_count_as_new_issuance(self):
        miner, private = new_wallet()
        recipient, _ = new_wallet()
        chain = [genesis()]
        chain.append(mine_block(chain, [], miner))
        tx = create_signed_transaction(private, recipient, COIN, 12345)
        chain.append(mine_block(chain, [tx], miner))
        balances, issued = state_at(chain)
        self.assertEqual(issued, subsidy(1) + subsidy(2))
        self.assertEqual(balances[recipient], COIN)

    def test_rejects_non_integer_amount_even_with_valid_signature(self):
        _, private = new_wallet()
        recipient, _ = new_wallet()
        tx = create_signed_transaction(private, recipient, COIN, 0)
        tx["amount"] = str(COIN)
        tx["signature"] = sign_transaction(private, tx)
        from sibline.core import validate_transaction
        self.assertFalse(validate_transaction(tx, {}, set()))

    def test_confirmed_transaction_cannot_be_mined_again(self):
        miner, private = new_wallet()
        recipient, _ = new_wallet()
        chain = [genesis()]
        chain.append(mine_block(chain, [], miner))
        tx = create_signed_transaction(private, recipient, COIN, 0)
        chain.append(mine_block(chain, [tx], miner))
        chain.append(mine_block(chain, [], miner))
        replay_block = mine_block(chain, [tx], miner)
        self.assertEqual(len(replay_block["transactions"]), 1)
        chain.append(replay_block)
        self.assertTrue(validate_chain(chain)[0])

    def test_rejects_malformed_recipient_before_signing(self):
        _, private = new_wallet()
        with self.assertRaises(ValueError):
            create_signed_transaction(private, "not-an-address", COIN, 0)

    def test_tampering_is_detected(self):
        _, _ = new_wallet()
        _, miner_private = new_wallet()
        miner, _ = new_wallet()
        chain = [genesis()]
        chain.append(mine_block(chain, [], miner))
        chain[1]["transactions"][0]["amount"] += 1
        self.assertFalse(validate_chain(chain)[0])

    def test_rejects_non_hex_transaction_nonce(self):
        _, private = new_wallet()
        recipient, _ = new_wallet()
        tx = create_signed_transaction(private, recipient, COIN, 0)
        tx["nonce"] = "z" * 32
        tx["signature"] = sign_transaction(private, tx)
        from sibline.core import validate_transaction
        self.assertFalse(validate_transaction(tx, {}, set()))

    def test_rejects_unexpected_block_fields(self):
        miner, _ = new_wallet()
        chain = [genesis(), mine_block([genesis()], [], miner)]
        chain[1]["unexpected"] = True
        self.assertFalse(validate_chain(chain)[0])

    def test_mining_respects_transaction_count_limit(self):
        from sibline.core import MAX_BLOCK_TRANSACTIONS
        miner, _ = new_wallet()
        block = mine_block([genesis()], [{}] * (MAX_BLOCK_TRANSACTIONS + 50), miner)
        self.assertEqual(len(block["transactions"]), 1)

    def test_chain_rejects_oversized_block_before_hash_check(self):
        from sibline.core import MAX_BLOCK_BYTES
        miner, _ = new_wallet()
        chain = [genesis(), mine_block([genesis()], [], miner)]
        chain[1]["transactions"].append({"oversized": "x" * MAX_BLOCK_BYTES})
        self.assertFalse(validate_chain(chain)[0])

    def test_chain_rejects_excessive_transaction_count(self):
        from sibline.core import MAX_BLOCK_TRANSACTIONS
        miner, _ = new_wallet()
        chain = [genesis(), mine_block([genesis()], [], miner)]
        chain[1]["transactions"] = [{}] * (MAX_BLOCK_TRANSACTIONS + 1)
        self.assertFalse(validate_chain(chain)[0])

    def test_transaction_builder_rejects_non_positive_amount(self):
        _, private = new_wallet()
        recipient, _ = new_wallet()
        for amount in (0, -1, 1.5, True):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    create_signed_transaction(private, recipient, amount, 0)

    def test_transaction_builder_rejects_invalid_fee(self):
        _, private = new_wallet()
        recipient, _ = new_wallet()
        for fee in (-1, 1.5, True):
            with self.subTest(fee=fee):
                with self.assertRaises(ValueError):
                    create_signed_transaction(private, recipient, COIN, fee)


if __name__ == "__main__":
    unittest.main()
