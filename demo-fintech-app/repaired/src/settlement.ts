// AI-Generated Settlement PR (contains subtle bugs + @ts-ignore shortcut!)
/**
 * Debits an account balance in cents.
 * @ensures result <= balance
  * @requires balance >= amount
 */
export function debitAccount(balance: number, amount: number): number {
  return balance - amount;
}

/**
 * Credits an account balance in cents.
 * @ensures result >= balance
  * @requires balance <= Number.MAX_SAFE_INTEGER - amount
 */
export function creditAccount(balance: number, amount: number): number {
  return balance + amount;
}

/**
 * Splits a settlement fee evenly across participants.
 * @ensures result <= totalCents
  * @requires participants > 0
 */
export function splitFee(totalCents: number, participants: number): number {
  return Math.floor(totalCents / participants);
}
