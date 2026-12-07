import type { ReactNode } from 'react';
import { orderStatuses, recommendationStatuses, type DispatchRecommendation, type DispatchWorkOrder } from '@/api/dispatch-contract';
import { statusLabels, type Machine } from '@/api/fleet';

type Tone = 'success' | 'warning' | 'danger' | 'attention' | 'info' | 'neutral';

const machineTones = {
  ok: 'success', attention: 'attention', warning: 'warning', critical: 'danger', maintenance: 'info', offline: 'neutral',
} satisfies Record<Machine['status'], Tone>;

const priorityTones = {
  P1: 'danger', P2: 'warning', P3: 'attention', P4: 'info',
} satisfies Record<DispatchRecommendation['priority'], Tone>;

const recommendationTones = {
  proposed: 'neutral', accepted: 'info', rejected: 'neutral', expired: 'warning', done: 'success',
} satisfies Record<DispatchRecommendation['status'], Tone>;

const workOrderTones = {
  new: 'neutral', planned: 'info', in_progress: 'info', done: 'success', cancelled: 'neutral',
} satisfies Record<DispatchWorkOrder['status'], Tone>;

export function StatusBadge({ children, tone }: { children: ReactNode; tone: Tone }) {
  return <span className="status-badge" data-tone={tone}>{children}</span>;
}

export function MachineStatus({ value }: { value: Machine['status'] }) {
  return <StatusBadge tone={machineTones[value]}>{statusLabels[value]}</StatusBadge>;
}

export function Priority({ value }: { value: DispatchRecommendation['priority'] }) {
  return <StatusBadge tone={priorityTones[value]}>{value}</StatusBadge>;
}

export function RecommendationRole({ isPrimary, id }: { isPrimary: boolean; id?: string }) {
  return <span id={id} className="recommendation-role">{isPrimary ? 'Primary' : 'Alternative'}</span>;
}

export function RecommendationStatus({ value }: { value: DispatchRecommendation['status'] }) {
  return <StatusBadge tone={recommendationTones[value]}>{recommendationStatuses[value]}</StatusBadge>;
}

export function WorkOrderStatus({ value }: { value: DispatchWorkOrder['status'] }) {
  return <StatusBadge tone={workOrderTones[value]}>{orderStatuses[value]}</StatusBadge>;
}
