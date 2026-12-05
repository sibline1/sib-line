# SIB LINE Token (BEP-20) — separate deployment track

This directory documents a proposed BEP-20 token on BNB Smart Chain. It is separate from the experimental independent-chain prototype documented in the repository root.

## Proposed parameters
- Name: SIB LINE
- Symbol: SIB
- Chain: BNB Smart Chain
- Standard: BEP-20 compatible ERC-20
- Fixed supply: 21,000,000 SIB
- Founder allocation: 10,000,000 SIB
- Market reserve: 10,000,000 SIB
- Project reserve: 1,000,000 SIB

## Honest status
This token has **not** been deployed. There is no mainnet contract address, market price, DEX pool, liquidity, or exchange listing. The market reserve is not liquidity: a trading pool also needs a paired asset such as USDT or BNB.

## Before deployment
1. Select and verify three distinct receiving wallet addresses.
2. Review and test the exact source code and constructor parameters.
3. Obtain an independent security review.
4. Deploy to BNB Smart Chain mainnet and verify source code on BscScan.
5. Only then consider a DEX pool, with transparently disclosed paired liquidity and risks.

No post-deployment mint function is included. Deployment still requires BNB for gas; pool liquidity requires additional assets. Do not share wallet seed phrases or private keys.
