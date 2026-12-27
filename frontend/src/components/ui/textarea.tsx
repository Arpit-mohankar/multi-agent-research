import type { ComponentProps } from 'react'
import { cn } from 'cn'

export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return (
    <textarea
      className={cn(
        'block field-sizing-content w-full resize-none rounded-md border border-ink/60 bg-paper px-3 py-2.5 text-base text-ink placeholder:text-soft focus-visible:border-ink disabled:cursor-not-allowed disabled:bg-wash aria-invalid:border-bad',
        className,
      )}
      {...props}
    />
  )
}
