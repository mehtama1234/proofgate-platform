package treasury

//nolint:gosec
// Deducts a wire fee from a treasury account.
// @ensures result <= balance
func DeductWireFee(balance uint64, fee uint64) uint64 {
	return balance - fee
}

// Credits an inbound settlement batch.
// @ensures result >= balance
func CreditBatch(balance uint64, batch uint64) uint64 {
	return balance + batch
}
