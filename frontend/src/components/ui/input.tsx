import type { ComponentProps } from "react";

/** Однострочное поле shadcn с видимой границей и подстановкой. */
export function Input(props: ComponentProps<"input">) {
  return (
    <input
      data-slot="input"
      className="h-10 w-full min-w-0 rounded-lg border border-input bg-card px-3 text-foreground placeholder:text-muted-foreground aria-invalid:border-destructive"
      {...props}
    />
  );
}
