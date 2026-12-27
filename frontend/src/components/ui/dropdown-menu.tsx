import type { ComponentProps } from 'react'
import { cn } from 'cn'
import { DropdownMenu as MenuPrimitive } from 'radix-ui'

export const DropdownMenu = MenuPrimitive.Root
export const DropdownMenuTrigger = MenuPrimitive.Trigger

export function DropdownMenuContent({
  className,
  ...props
}: ComponentProps<typeof MenuPrimitive.Content>) {
  return (
    <MenuPrimitive.Portal>
      <MenuPrimitive.Content
        align="end"
        sideOffset={6}
        collisionPadding={16}
        className={cn(
          'z-50 min-w-44 rounded-md border border-ink bg-paper py-1 text-sm text-ink shadow-[0_6px_20px_-8px_rgb(0_0_0/0.35)]',
          className,
        )}
        {...props}
      />
    </MenuPrimitive.Portal>
  )
}

export function DropdownMenuItem({
  className,
  ...props
}: ComponentProps<typeof MenuPrimitive.Item>) {
  return (
    <MenuPrimitive.Item
      className={cn(
        'block w-full cursor-pointer px-3 py-2 text-left outline-none data-[highlighted]:bg-wash',
        className,
      )}
      {...props}
    />
  )
}
