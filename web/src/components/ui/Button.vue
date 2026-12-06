<script setup lang="ts">
import { cn } from "../../lib/utils";
import { cva, type VariantProps } from "class-variance-authority";

const buttonVariants = cva(
  // 基线（Notion 纸面）：hover 只变色 150ms，无位移无缩放
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded border border-transparent font-medium transition-colors duration-150 disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40",
  {
    variants: {
      variant: {
        // 主操作 = 墨色实底（Notion 的 primary 按钮语言）
        primary: "bg-ink text-white hover:bg-ink-strong",
        // 中性面：白底 + 1px 发丝线，hover 变灰
        default: "border-line bg-surface text-text hover:bg-surface-2",
        ghost: "text-muted hover:bg-surface-2 hover:text-text",
        text: "text-primary-strong hover:bg-primary/10",
        danger: "border-danger/30 text-danger hover:bg-danger-weak",
      },
      size: {
        sm: "h-8 px-3 text-[13px]",
        md: "h-9 px-4 text-sm",
      },
    },
    defaultVariants: { variant: "default", size: "md" },
  },
);

const props = defineProps<{
  variant?: VariantProps<typeof buttonVariants>["variant"];
  size?: VariantProps<typeof buttonVariants>["size"];
  class?: string;
}>();
</script>

<template>
  <button :class="cn(buttonVariants({ variant, size }), props.class)">
    <slot />
  </button>
</template>
