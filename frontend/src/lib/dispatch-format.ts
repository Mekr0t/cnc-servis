export const euros = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' });
export const decimal = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const time = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });

export function displayDate(value: string | null): string {
  return value ? time.format(new Date(value)) : '—';
}

export function asLocalInput(value: string | null): string {
  if (!value) return '';
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function formDate(data: FormData, name: string): string | undefined {
  const value = data.get(name);
  if (typeof value !== 'string' || value === '') return undefined;
  const parsed = new Date(value);
  return Number.isFinite(parsed.getTime()) ? parsed.toISOString() : undefined;
}

export function optionalId(value: FormDataEntryValue | null): number | undefined {
  if (typeof value !== 'string' || !/^[1-9]\d*$/.test(value)) return undefined;
  const id = Number(value);
  return Number.isSafeInteger(id) ? id : undefined;
}

export function technicianLabel(order: { technician_id: number | null; technician_name?: string | null }): string {
  return order.technician_name ?? (order.technician_id === null ? 'Unassigned' : `Technician #${order.technician_id}`);
}
