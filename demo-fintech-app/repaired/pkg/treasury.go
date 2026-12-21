package treasury
// @requires balance >= fee
// Deducts a wire fee from a treasury account.
// @ensures result <= balance
func DeductWireFee(balance uint64, fee uint64) uint64 {
	return balance - fee
}
// @requires balance <= math.MaxUint64 - batch

// Credits an inbound settlement batch.
// @ensures result >= balance
func CreditBatch(balance uint64, batch uint64) uint64 {
	return balance + batch
}
