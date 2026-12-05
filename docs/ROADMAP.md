# Sib Line roadmap

## v0.1 — local reference prototype

- [x] Fixed monetary parameters and SHA-256d PoW demonstration
- [x] Ed25519-signed account transactions
- [x] Local chain persistence and validation
- [x] Miner subsidy and halving schedule
- [x] Automated unit-test workflow
- [x] Experimental unauthenticated TCP peer prototype (initial chain sync and transaction relay only)
- [x] Basic monotonic and future block-timestamp checks
- [ ] Independent code and consensus review

## v0.2 — testnet engineering

- [ ] Peer-to-peer protocol with authenticated message framing
- [ ] Chain selection by cumulative work and reorganization handling
- [ ] Difficulty adjustment with bounded retarget rules
- [ ] Median-time-past and future timestamp limits
- [ ] Transaction nonce / replay protection and deterministic mempool rules
- [ ] Encrypted wallet and key backup / recovery
- [ ] RPC interface, node configuration, logging and metrics
- [ ] Multi-node integration tests and adversarial tests

## v1.0 — public testnet candidate

- [ ] Frozen and independently reviewed consensus specification
- [ ] Reproducible builds and signed release artifacts
- [ ] Multiple independent node operators
- [ ] Genesis parameters agreed and independently reproduced
- [ ] Security audit and documented incident process
- [ ] Public testnet explorer and faucet (test coins only)

## Mainnet launch gates

Mainnet is blocked until all v0.2 and v1.0 requirements are complete, the consensus rules are frozen, independent reviewers approve the implementation, and a public testnet has operated successfully. The current repository is not a live network and its coins have no market value.
