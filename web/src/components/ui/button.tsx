import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const styles = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition duration-200 disabled:opacity-50 [&_svg]:size-5 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-linear-to-b from-gold-top to-gold text-on-gold shadow-card hover:brightness-110", // at most one per screen
        outline: "border border-control bg-card hover:bg-muted",
        quiet: "hover:bg-muted",
      },
      size: { md: "h-11 px-4", lg: "h-13 px-6 text-lg", icon: "size-11" },
    },
    defaultVariants: { variant: "outline", size: "md" },
  },
);

type Props = ComponentProps<"button"> & VariantProps<typeof styles> & { asChild?: boolean };

/** `asChild` gives a link the look of a button (shadcn/ui convention). */
export function Button({ className, variant, size, asChild, ...props }: Props) {
  const Tag = asChild ? Slot.Root : "button";
  return <Tag className={cn(styles({ variant, size }), className)} {...props} />;
}
