from __future__ import annotations

import argparse
import asyncio
import json
from decimal import Decimal, InvalidOperation
import logging
import os
from pathlib import Path

from .core import (
    CHAIN_FILE, MEMPOOL_FILE, WALLET_DIR, COIN, create_signed_transaction,
    format_sib, load_chain, load_mempool, mine_block, new_wallet, save_json,
    validate_chain,
)


def to_units(value: str, allow_zero: bool = False) -> int:
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise SystemExit(f"Invalid SIB amount: {value}") from exc
    scaled = amount * COIN
    if (not amount.is_finite() or amount < 0 or (amount == 0 and not allow_zero)
            or scaled != scaled.to_integral_value()):
        raise SystemExit("Amount must be positive and have at most 8 decimal places.")
    return int(scaled)


def wallet_path(name: str) -> Path:
    if not name or len(name) > 32 or not all(ch.isalnum() or ch in "-_" for ch in name):
        raise SystemExit("Wallet name may contain only letters, numbers, hyphens and underscores (max 32).")
    return WALLET_DIR / f"{name}.json"


def command_wallet(args: argparse.Namespace) -> None:
    WALLET_DIR.mkdir(exist_ok=True)
    public, private = new_wallet()
    path = wallet_path(args.name)
    if path.exists():
        raise SystemExit(f"Wallet already exists: {path}")
    path.write_text(json.dumps({"address": public, "private_key": private}, indent=2) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    print(f"Wallet created: {path}")
    print(f"Address: {public}")
    print("WARNING: This experimental wallet stores an unencrypted private key.")
    print("Never use it for real funds or share the wallet file.")


def command_init(_: argparse.Namespace) -> None:
    chain = load_chain()
    print(f"SIB chain initialized. Height: {len(chain) - 1}")


def command_mine(args: argparse.Namespace) -> None:
    try:
        if len(args.address) != 64 or len(bytes.fromhex(args.address)) != 32:
            raise ValueError
    except (TypeError, ValueError):
        raise SystemExit("Miner address must be a 32-byte public-key hex string.")
    chain = load_chain()
    valid, reason = validate_chain(chain)
    if not valid:
        raise SystemExit(f"Refusing to mine on an invalid chain: {reason}")
    mempool = load_mempool()
    block = mine_block(chain, mempool, args.address)
    chain.append(block)
    save_json(CHAIN_FILE, chain)
    save_json(MEMPOOL_FILE, [])
    print(f"Mined block {block['height']}: {block['hash']}")
    print(f"Block reward: {format_sib(block['transactions'][0]['amount'])} SIB")
    print("Restart connected nodes or use peer chain sync to distribute this block.")


def command_send(args: argparse.Namespace) -> None:
    wallet = json.loads(wallet_path(args.wallet).read_text(encoding="utf-8"))
    amount = to_units(args.amount)
    fee = to_units(args.fee, allow_zero=True)
    tx = create_signed_transaction(wallet["private_key"], args.to, amount, fee)
    mempool = load_mempool()
    mempool.append(tx)
    save_json(MEMPOOL_FILE, mempool)
    print(f"Transaction queued: {args.to} amount={format_sib(amount)} SIB (fee {format_sib(fee)} SIB)")
    print("It is not confirmed until included in a valid mined block.")


def command_balance(args: argparse.Namespace) -> None:
    chain = load_chain()
    ok, reason = validate_chain(chain)
    if not ok:
        raise SystemExit(f"Chain validation failed: {reason}")
    from .core import state_at
    balances, issued = state_at(chain)
    print(f"Balance: {format_sib(balances.get(args.address, 0))} SIB")
    print(f"Total issued: {format_sib(issued)} SIB")


def command_validate(_: argparse.Namespace) -> None:
    chain = load_chain()
    ok, reason = validate_chain(chain)
    print(f"Valid: {ok} ({reason})")
    if not ok:
        raise SystemExit(1)


def command_info(_: argparse.Namespace) -> None:
    chain = load_chain()
    from .core import MAX_SUPPLY, POW_ZERO_HEX, TARGET_BLOCK_SECONDS, HALVING_INTERVAL
    _, issued = __import__("sibline.core", fromlist=["state_at"]).state_at(chain)
    print("Sib Line (SIB) experimental chain")
    print(f"Height: {len(chain) - 1}")
    print(f"Supply: {format_sib(issued)} / {format_sib(MAX_SUPPLY)} SIB")
    print(f"Target block interval: {TARGET_BLOCK_SECONDS} seconds")
    print(f"Halving interval: {HALVING_INTERVAL} blocks")
    print(f"PoW: SHA-256d, {POW_ZERO_HEX} leading hexadecimal zeroes (fixed devnet difficulty)")


def command_node(args: argparse.Namespace) -> None:
    from .node import Node
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    node = Node(host=args.host, port=args.port, peers=args.peer)
    try:
        asyncio.run(node.start())
    except KeyboardInterrupt:
        print("SIB node stopped.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sibline", description="Sib Line experimental PoW chain")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="initialize local chain")
    p.set_defaults(func=command_init)
    p = sub.add_parser("wallet", help="create a local experimental wallet")
    p.add_argument("--name", default="default")
    p.set_defaults(func=command_wallet)
    p = sub.add_parser("mine", help="mine one block to an address")
    p.add_argument("--address", required=True)
    p.set_defaults(func=command_mine)
    p = sub.add_parser("send", help="queue a signed transaction")
    p.add_argument("--wallet", default="default")
    p.add_argument("--to", required=True)
    p.add_argument("--amount", required=True)
    p.add_argument("--fee", default="0.00001")
    p.set_defaults(func=command_send)
    p = sub.add_parser("balance", help="show an address balance")
    p.add_argument("--address", required=True)
    p.set_defaults(func=command_balance)
    p = sub.add_parser("validate", help="validate local chain")
    p.set_defaults(func=command_validate)
    p = sub.add_parser("info", help="show chain parameters")
    p.set_defaults(func=command_info)
    p = sub.add_parser("node", help="run a development P2P node")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=18444)
    p.add_argument("--peer", action="append", default=[], help="peer host:port (repeatable)")
    p.set_defaults(func=command_node)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
