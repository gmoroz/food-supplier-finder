import * as SwitchPrimitive from "@radix-ui/react-switch";
import type { ComponentProps } from "react";

/** Переключатель shadcn с состоянием и клавиатурным управлением Radix. */
export function Switch(props: ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      data-slot="switch"
      className="inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border border-input bg-muted p-0.5 data-[state=checked]:border-primary data-[state=checked]:bg-primary"
      {...props}
    >
      <SwitchPrimitive.Thumb
        data-slot="switch-thumb"
        className="block size-4 rounded-full bg-input transition-transform data-[state=checked]:translate-x-5 data-[state=checked]:bg-card"
      />
    </SwitchPrimitive.Root>
  );
}
