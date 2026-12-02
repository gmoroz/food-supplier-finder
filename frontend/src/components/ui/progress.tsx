import type { ComponentProps } from "react";

/** Индикатор на палитре shadcn с нативной семантикой прогресса. */
export function Progress(props: ComponentProps<"progress">) {
  return (
    <progress
      data-slot="progress"
      className="h-2 w-full appearance-none overflow-hidden rounded-full bg-muted [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-primary"
      {...props}
    />
  );
}
