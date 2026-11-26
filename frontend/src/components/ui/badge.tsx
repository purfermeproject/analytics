import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap", {
  variants: {
    variant: {
      default: "border-transparent bg-primary text-primary-foreground",
      secondary: "border-transparent bg-secondary text-secondary-foreground",
      outline: "text-foreground",
      success: "border-transparent bg-[color-mix(in_srgb,var(--status-good)_15%,transparent)] text-[var(--status-good)]",
      warning: "border-transparent bg-[color-mix(in_srgb,var(--status-warn)_15%,transparent)] text-[var(--status-warn)]",
      danger: "border-transparent bg-[color-mix(in_srgb,var(--status-bad)_14%,transparent)] text-[var(--status-bad)]",
      muted: "border-transparent bg-muted text-muted-foreground",
    },
  },
  defaultVariants: { variant: "default" },
});

export function Badge({ className, variant, ...props }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
