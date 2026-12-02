import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** Плоская поверхность карточки shadcn. */
export function Card({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      data-slot="card"
      className={cn(
        "min-w-0 rounded-xl border border-border bg-card text-card-foreground",
        className,
      )}
      {...props}
    />
  );
}
