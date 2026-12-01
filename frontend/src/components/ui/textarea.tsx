import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** Многострочное поле каркаса. */
export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "min-h-24 rounded-md border border-border bg-background p-2 text-foreground",
        className,
      )}
      {...props}
    />
  );
}
