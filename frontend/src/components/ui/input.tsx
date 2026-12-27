import type { ComponentProps } from 'react'
import { cn } from 'cn'

export function Input({ className, ...props }: ComponentProps<'input'>) {
  return (
    <input
      className={cn(
        'h-9 w-full min-w-0 rounded-md border border-ink/40 bg-paper px-3 text-base text-ink placeholder:text-soft focus-visible:border-ink sm:text-sm',
        className,
      )}
      {...props}
    />
  )
}
