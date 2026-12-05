"""Sib Line experimental account-based Proof-of-Work chain.

This is a research/devnet reference implementation, not production consensus software.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey,
)

COIN = 100_000_000
MAX_SUPPLY = 21_000_000 * COIN
INITIAL_REWARD = 50 * COIN
HALVING_INTERVAL = 210_000
TARGET_BLOCK_SECONDS = 600
POW_ZERO_HEX = 4
MAX_BLOCK_BYTES = 1_000_000
MAX_BLOCK_TRANSACTIONS = 1_000
CHAIN_FILE = Path("sibline-chain.json")
MEMPOOL_FILE = Path("sibline-mempool.json")
WALLET_DIR = Path("wallets")


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256d(data: bytes) -> str:
    return hashlib.sha256(hashlib.sha256(data).digest()).hexdigest()


def subsidy(height: int) -> int:
    halvings = height // HALVING_INTERVAL
    return 0 if halvings >= 64 else INITIAL_REWARD >> halvings


def new_wallet() -> tuple[str, str]:
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public = key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return public.hex(), private.hex()


def sign_transaction(private_hex: str, tx: dict[str, Any]) -> str:
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))
    unsigned = {k: v for k, v in tx.items() if k != "signature"}
    return key.sign(canonical(unsigned)).hex()


def verify_transaction(tx: dict[str, Any]) -> bool:
    try:
        public = bytes.fromhex(tx["sender"])
        signature = bytes.fromhex(tx["signature"])
        unsigned = {k: v for k, v in tx.items() if k != "signature"}
        Ed25519PublicKey.from_public_bytes(public).verify(signature, canonical(unsigned))
        return True
    except Exception:
        return False


def transaction_id(tx: dict[str, Any]) -> str:
    return sha256d(canonical(tx))


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def genesis() -> dict[str, Any]:
    block = {
        "height": 0, "previous_hash": "0" * 64, "timestamp": 0,
        "transactions": [], "nonce": 0,
    }
    block["hash"] = sha256d(canonical(block))
    return block


def load_chain(path: Path = CHAIN_FILE) -> list[dict[str, Any]]:
    chain = load_json(path, None)
    if chain is None:
        chain = [genesis()]
        save_json(path, chain)
    return chain


def load_mempool(path: Path = MEMPOOL_FILE) -> list[dict[str, Any]]:
    return load_json(path, [])


def state_at(chain: list[dict[str, Any]]) -> tuple[dict[str, int], int]:
    balances: dict[str, int] = {}
    issued = 0
    for block in chain[1:]:
        for index, tx in enumerate(block["transactions"]):
            if index == 0:
                amount = int(tx["amount"])
                balances[tx["recipient"]] = balances.get(tx["recipient"], 0) + amount
                issued += subsidy(int(block["height"]))
            else:
                sender, recipient = tx["sender"], tx["recipient"]
                amount, fee = int(tx["amount"]), int(tx["fee"])
                balances[sender] = balances.get(sender, 0) - amount - fee
                balances[recipient] = balances.get(recipient, 0) + amount
    return balances, issued


def validate_transaction(tx: dict[str, Any], balances: dict[str, int],
                         seen: set[str], allow_coinbase: bool = False) -> bool:
    try:
        if allow_coinbase:
            return (
                set(tx) == {"sender", "recipient", "amount", "fee", "signature"}
                and tx["sender"] == "COINBASE"
                and type(tx["fee"]) is int
                and tx["fee"] == 0
                and type(tx["amount"]) is int
                and tx["amount"] > 0
                and tx["signature"] == ""
                and isinstance(tx["recipient"], str)
                and len(tx["recipient"]) == 64
                and len(bytes.fromhex(tx["recipient"])) == 32
            )
        required = {"sender", "recipient", "amount", "fee", "nonce", "signature"}
        if set(tx) != required or not verify_transaction(tx):
            return False
        if type(tx["amount"]) is not int or type(tx["fee"]) is not int:
            return False
        amount, fee = tx["amount"], tx["fee"]
        if (amount <= 0 or fee < 0
                or not isinstance(tx["sender"], str) or len(tx["sender"]) != 64
                or len(bytes.fromhex(tx["sender"])) != 32
                or not isinstance(tx["recipient"], str) or len(tx["recipient"]) != 64
                or len(bytes.fromhex(tx["recipient"])) != 32
                or not isinstance(tx["nonce"], str) or len(tx["nonce"]) != 32
                or len(bytes.fromhex(tx["nonce"])) != 16):
            return False
        txid = transaction_id(tx)
        if txid in seen or balances.get(tx["sender"], 0) < amount + fee:
            return False
        seen.add(txid)
        balances[tx["sender"]] -= amount + fee
        balances[tx["recipient"]] = balances.get(tx["recipient"], 0) + amount
        return True
    except (KeyError, TypeError, ValueError):
        return False


def validate_chain(chain: list[dict[str, Any]]) -> tuple[bool, str]:
    if not chain or chain[0] != genesis():
        return False, "Invalid genesis block"
    balances: dict[str, int] = {}
    issued = 0
    seen: set[str] = set()
    previous = chain[0]
    for expected_height, block in enumerate(chain[1:], start=1):
        try:
            if not isinstance(block, dict) or set(block) != {
                "height", "previous_hash", "timestamp", "transactions", "nonce", "hash"
            }:
                return False, f"Unexpected block structure at height {expected_height}"
            block_hash = block["hash"]
            unhashed = {k: v for k, v in block.items() if k != "hash"}
            if (not isinstance(block_hash, str) or len(block_hash) != 64
                    or block_hash != block_hash.lower()
                    or len(bytes.fromhex(block_hash)) != 32):
                return False, f"Invalid block hash encoding at height {expected_height}"
            if type(block["height"]) is not int or block["height"] != expected_height:
                return False, f"Wrong height at block {expected_height}"
            if type(block["nonce"]) is not int or block["nonce"] < 0:
                return False, f"Invalid nonce at height {expected_height}"
            if block["previous_hash"] != previous["hash"]:
                return False, f"Broken previous-hash link at block {expected_height}"
            if (type(block["timestamp"]) is not int
                    or block["timestamp"] <= previous["timestamp"]
                    or block["timestamp"] > int(time.time()) + 7_200):
                return False, f"Invalid timestamp at height {expected_height}"
            encoded_block = canonical(unhashed)
            if len(encoded_block) > MAX_BLOCK_BYTES:
                return False, f"Block exceeds size limit at height {expected_height}"
            if sha256d(encoded_block) != block_hash:
                return False, f"Invalid block hash at height {expected_height}"
            if not block_hash.startswith("0" * POW_ZERO_HEX):
                return False, f"Insufficient proof of work at height {expected_height}"
            txs = block["transactions"]
            if (not isinstance(txs, list) or not txs
                    or len(txs) > MAX_BLOCK_TRANSACTIONS
                    or not isinstance(txs[0], dict)
                    or txs[0].get("sender") != "COINBASE"):
                return False, f"Invalid transaction count or missing coinbase at height {expected_height}"
            if len([t for t in txs if t["sender"] == "COINBASE"]) != 1:
                return False, f"Multiple coinbase transactions at height {expected_height}"
            fees = 0
            for tx in txs[1:]:
                if not validate_transaction(tx, balances, seen):
                    return False, f"Invalid transaction at height {expected_height}"
                fees += int(tx["fee"])
            reward = subsidy(expected_height)
            coinbase_amount = int(txs[0]["amount"])
            if coinbase_amount != reward + fees:
                return False, f"Incorrect miner reward at height {expected_height}"
            if issued + reward > MAX_SUPPLY:
                return False, f"Supply cap exceeded at height {expected_height}"
            if not validate_transaction(txs[0], balances, seen, allow_coinbase=True):
                return False, f"Invalid coinbase at height {expected_height}"
            balances[txs[0]["recipient"]] = balances.get(txs[0]["recipient"], 0) + coinbase_amount
            issued += reward
            previous = block
        except (KeyError, TypeError, ValueError):
            return False, f"Malformed block at height {expected_height}"
    return True, "OK"


def mine_block(chain: list[dict[str, Any]], transactions: list[dict[str, Any]],
               miner: str) -> dict[str, Any]:
    balances, _ = state_at(chain)
    valid: list[dict[str, Any]] = []
    seen: set[str] = {
        transaction_id(tx)
        for historical_block in chain[1:]
        for tx in historical_block["transactions"][1:]
    }
    fees = 0
    for tx in transactions:
        if len(valid) >= MAX_BLOCK_TRANSACTIONS - 1:
            break
        if validate_transaction(tx, balances, seen):
            valid.append(tx)
            fees += int(tx["fee"])
    height = len(chain)
    reward = subsidy(height)
    block: dict[str, Any] = {
        "height": height,
        "previous_hash": chain[-1]["hash"],
        "timestamp": max(int(time.time()), chain[-1]["timestamp"] + 1),
        "transactions": [{
            "sender": "COINBASE", "recipient": miner,
            "amount": reward + fees, "fee": 0, "signature": "",
        }] + valid,
        "nonce": 0,
    }
    while len(canonical(block)) > MAX_BLOCK_BYTES and valid:
        removed = valid.pop()
        fees -= int(removed["fee"])
        block["transactions"].pop()
        block["transactions"][0]["amount"] -= int(removed["fee"])
    if len(canonical(block)) > MAX_BLOCK_BYTES:
        raise ValueError("Block header and coinbase exceed the maximum block size")
    while True:
        digest = sha256d(canonical(block))
        if digest.startswith("0" * POW_ZERO_HEX):
            block["hash"] = digest
            return block
        block["nonce"] += 1


def create_signed_transaction(private_hex: str, recipient: str,
                              amount: int, fee: int = 1_000) -> dict[str, Any]:
    if type(amount) is not int or amount <= 0:
        raise ValueError("Transaction amount must be a positive integer number of satoshis")
    if type(fee) is not int or fee < 0:
        raise ValueError("Transaction fee must be a non-negative integer number of satoshis")
    try:
        if len(bytes.fromhex(recipient)) != 32:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError("Recipient must be a 32-byte hexadecimal SIB address") from exc
    public = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex)).public_key()
    sender = public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    ).hex()
    tx: dict[str, Any] = {
        "sender": sender, "recipient": recipient,
        "amount": int(amount), "fee": int(fee), "nonce": secrets.token_hex(16), "signature": "",
    }
    tx["signature"] = sign_transaction(private_hex, tx)
    return tx


def format_sib(units: int) -> str:
    return f"{units // COIN}.{units % COIN:08d}"
