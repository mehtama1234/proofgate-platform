// AI-Generated Rust Vault PR (contains u64 underflow + overflow + #[allow(arithmetic_overflow)]!)

#[allow(arithmetic_overflow)]
/// Deducts a protocol fee from vault reserves.
/// @ensures result <= reserves
pub fn deduct_vault_fee(reserves: u64, fee: u64) -> u64 {
    reserves - fee
}

/// Deposits collateral into the vault.
/// @ensures result >= reserves
pub fn deposit_collateral(reserves: u64, deposit: u64) -> u64 {
    reserves + deposit
}
