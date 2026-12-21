// SPDX-License-Identifier: Apache-2.0
pragma solidity ^0.8.24;

contract EscrowVault {
    /// @notice Withdraws tokens from an escrow balance (AI used dangerous unchecked!)
    /// @ensures result <= balance
    function withdrawEscrow(uint256 balance, uint256 amount) external pure returns (uint256) {
        require(balance >= amount, "ProofGate: underflow");
        return balance - amount;
    }

    /// @notice Credits staking yield to a vault balance
    /// @ensures result >= balance
    function creditYield(uint256 balance, uint256 yieldAmt) external pure returns (uint256) {
        require(balance <= type(uint256).max - yieldAmt, "ProofGate: overflow");
        return balance + yieldAmt;
    }
}
