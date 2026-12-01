import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** Семантическая таблица каркаса. */
export function Table({ className, ...props }: ComponentProps<"table">) {
  return <table data-slot="table" className={cn("w-full text-left", className)} {...props} />;
}
