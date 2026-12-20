import type { ComponentProps } from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { twMerge } from "tailwind-merge";

const buttonVariants = cva(
  "inline-flex justify-center items-center gap-2 font-semibold rounded-xl px-4 min-h-11 transition hover:brightness-95 disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "bg-[var(--orange)] text-[var(--on-orange)]",
        secondary: "bg-[var(--panel)] border border-[var(--line)]",
        ghost: "hover:bg-[var(--soft)]",
        danger: "bg-red-700 text-white",
      },
    },
    defaultVariants: { variant: "default" },
  },
);
export function Button({
  asChild,
  variant,
  className,
  ...props
}: ComponentProps<"button"> & {
  asChild?: boolean;
  variant?: "default" | "secondary" | "ghost" | "danger";
}) {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      className={twMerge(buttonVariants({ variant }), className)}
      {...props}
    />
  );
}
