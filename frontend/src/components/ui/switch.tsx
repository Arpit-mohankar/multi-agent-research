import type { ComponentProps } from 'react'
import { cn } from 'cn'
import { Switch as SwitchPrimitive } from 'radix-ui'

export function Switch({ className, ...props }: ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      className={cn(
        'inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-ink/60 bg-paper p-0.5 disabled:cursor-not-allowed disabled:opacity-40 data-[state=checked]:border-ink data-[state=checked]:bg-ink',
        className,
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb className="size-3.5 rounded-full bg-ink/60 transition-transform data-[state=checked]:translate-x-4 data-[state=checked]:bg-paper" />
    </SwitchPrimitive.Root>
  )
}
