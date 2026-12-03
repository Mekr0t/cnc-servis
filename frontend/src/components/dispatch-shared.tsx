import type { Technician } from '@/api/dispatch-contract';
import { Button } from './ui/button';

export function DispatchError({ message, busy, onRetry }: { message: string; busy: boolean; onRetry: () => void }) {
  return (
    <div className="fleet-error">
      <p role="alert">{message}</p>
      <Button type="button" disabled={busy} onClick={onRetry}>{busy ? 'Retrying…' : 'Retry'}</Button>
    </div>
  );
}

export function Priority({ value }: { value: string }) {
  return <span className="dispatch-priority" data-priority={value}>{value}</span>;
}

export function TechnicianField({ id, items, selected, unavailable }: {
  id: string; items?: readonly Technician[]; selected?: number | null; unavailable: boolean;
}) {
  return (
    <div>
      <label htmlFor={id}>Technician (optional)</label>
      <select id={id} name="technician" defaultValue={selected ?? ''} disabled={unavailable}>
        <option value="">Unassigned</option>
        {selected != null && !items?.some((item) => item.id === selected) && (
          <option value={selected}>Current technician</option>
        )}
        {items?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </div>
  );
}
