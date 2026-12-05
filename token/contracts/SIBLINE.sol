// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// Compile with OpenZeppelin Contracts v5.x
import "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/**
 * @title SIBLINE
 * @notice Proposed fixed-supply BEP-20-compatible token.
 * @dev Deploy only after independent review and address verification.
 *      No owner, mint-after-deployment, tax, blacklist, pause, or proxy.
 */
contract SIBLINE is ERC20 {
    uint256 public constant FOUNDER_ALLOCATION = 10_000_000 * 10 ** 18;
    uint256 public constant MARKET_RESERVE = 10_000_000 * 10 ** 18;
    uint256 public constant PROJECT_RESERVE = 1_000_000 * 10 ** 18;
    uint256 public constant MAX_SUPPLY =
        FOUNDER_ALLOCATION + MARKET_RESERVE + PROJECT_RESERVE;

    constructor(
        address founderWallet,
        address marketReserveWallet,
        address projectReserveWallet
    ) ERC20("SIB LINE", "SIB") {
        require(founderWallet != address(0), "Founder wallet is zero");
        require(marketReserveWallet != address(0), "Market wallet is zero");
        require(projectReserveWallet != address(0), "Project wallet is zero");
        require(
            founderWallet != marketReserveWallet &&
            founderWallet != projectReserveWallet &&
            marketReserveWallet != projectReserveWallet,
            "Wallets must be distinct"
        );

        _mint(founderWallet, FOUNDER_ALLOCATION);
        _mint(marketReserveWallet, MARKET_RESERVE);
        _mint(projectReserveWallet, PROJECT_RESERVE);
    }
}
