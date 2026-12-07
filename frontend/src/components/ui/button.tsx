import { Slot } from '@radix-ui/react-slot';
import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

export function Button({
  asChild = false,
  className,
  ...props
}: ComponentProps<'button'> & { asChild?: boolean }) {
  const Component = asChild ? Slot : 'button';
  return (
    <Component
      data-slot="button"
      className={cn(
        'inline-flex min-h-11 items-center justify-center rounded px-4 font-semibold',
        'bg-primary text-primary-foreground hover:bg-primary/85 disabled:opacity-60',
        className,
      )}
      {...props}
    />
  );
}
