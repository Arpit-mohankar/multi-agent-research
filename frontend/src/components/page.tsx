import type { ReactNode } from 'react'
import { cn } from 'cn'

/** Starts at the same left edge as the header, whatever its width. */
export function Page({
  title,
  className,
  children,
}: {
  title: string
  className?: string
  children: ReactNode
}) {
  return (
    <div className="page pt-10">
      <title>{title}</title>
      <div className={cn('max-w-4xl', className)}>{children}</div>
    </div>
  )
}
