# SIB consensus rules — experimental v0.1

This document describes the current reference implementation. It is not a mainnet launch specification.

## Monetary units

- Currency: SIB
- Smallest unit: 1 sat (1 / 100,000,000 SIB)
- Maximum issuance target: 21,000,000 SIB
- Initial block subsidy: 50 SIB
- Halving interval: 210,000 blocks
- Subsidy: floor(50 SIB / 2^(height // 210,000))
- Fees are paid to the miner in addition to the block subsidy.
- There is no premine or genesis allocation in this prototype.

## Block production

- Consensus family: Proof of Work
- Hash: double SHA-256 (SHA-256d)
- Target block interval: 600 seconds
- Current prototype PoW: fixed requirement of four leading hexadecimal zeroes.
- Maximum serialized block size: 1,000,000 bytes.
- Maximum transactions per block: 1,000, including the coinbase transaction.
- The prototype does not yet implement retargeting. The fixed target is for local experimentation only.

## Transactions and accounts

- Account identifiers are 32-byte Ed25519 public keys, represented as lowercase hex.
- Transactions contain sender, recipient, amount in satoshis, fee in satoshis, and Ed25519 signature.
- Transactions are signed over canonical JSON (sorted keys, compact separators).
- The prototype uses an account-balance state model, not Bitcoin's UTXO model.

## Explicitly not implemented

An early TCP peer protocol exists for development only. It supports a network/version handshake, basic chain exchange, and signed transaction relay, but has no peer authentication, encryption, discovery, robust reconnection, cumulative-chain-work fork choice, difficulty retargeting, timestamp median rules, fee policy, transaction expiry, persistent mempool policy, encrypted wallet, hardware wallet, RPC server, pruning, SPV, block explorer, or production-grade DoS protections.

A network must not be advertised as decentralized or production-ready until these consensus and networking components have been independently designed, reviewed, implemented, and tested.
