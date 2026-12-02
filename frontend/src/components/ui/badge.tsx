import type { ComponentProps } from "react";

/** Компактная подпись shadcn на вторичной поверхности. */
export function Badge(props: ComponentProps<"span">) {
  return (
    <span
      data-slot="badge"
      className="inline-flex items-center rounded-md bg-secondary px-2 py-1 text-sm font-medium text-secondary-foreground"
      {...props}
    />
  );
}
