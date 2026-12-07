import { Button } from './ui/button';

export function LoadError({ message, busy, onRetry }: { message: string; busy: boolean; onRetry: () => void }) {
  return (
    <div className="load-error">
      <p role="alert">{message}</p>
      <Button type="button" disabled={busy} onClick={onRetry}>{busy ? 'Retrying…' : 'Retry'}</Button>
    </div>
  );
}
