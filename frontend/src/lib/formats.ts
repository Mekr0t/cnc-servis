export const probability = new Intl.NumberFormat('en-GB', { style: 'percent', maximumFractionDigits: 1 });
export const wholeNumber = new Intl.NumberFormat('en-GB');
export const decimal = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
export const oneDecimal = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 });
export const euros = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' });
export const metricScore = new Intl.NumberFormat('en-GB', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
export const signedContribution = new Intl.NumberFormat('en-GB', { maximumSignificantDigits: 3, signDisplay: 'exceptZero' });

const dateTime = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });

export function displayDate(value: string | null): string {
  return value ? dateTime.format(new Date(value)) : '—';
}
