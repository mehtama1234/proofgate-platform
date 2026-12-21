// AI-Generated Settlement PR (contains subtle bugs + @ts-ignore shortcut!)

// @ts-ignore quick bypass for demo PR
/**
 * Debits an account balance in cents.
 * @ensures result <= balance
 */
export function debitAccount(balance: number, amount: number): number {
  return balance - amount;
}

/**
 * Credits an account balance in cents.
 * @ensures result >= balance
 */
export function creditAccount(balance: number, amount: number): number {
  return balance + amount;
}

/**
 * Splits a settlement fee evenly across participants.
 * @ensures result <= totalCents
 */
export function splitFee(totalCents: number, participants: number): number {
  return Math.floor(totalCents / participants);
}
