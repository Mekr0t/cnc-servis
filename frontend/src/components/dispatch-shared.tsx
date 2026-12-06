import { useState } from 'react';
import type { Technician } from '@/api/dispatch-contract';

export function TechnicianField({ id, items, selected, unavailable }: {
  id: string; items?: readonly Technician[]; selected?: number | null; unavailable: boolean;
}) {
  const [value, setValue] = useState(selected == null ? '' : String(selected));
  return (
    <div>
      <label htmlFor={id}>Technician (optional)</label>
      <select id={id} name="technician" value={value} onChange={(event) => setValue(event.target.value)} disabled={unavailable}>
        <option value="">Unassigned</option>
        {value !== '' && !items?.some((item) => String(item.id) === value) && (
          <option value={value}>Current technician</option>
        )}
        {items?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </div>
  );
}
