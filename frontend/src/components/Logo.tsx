import { cn } from "@/utils";

export function Logo({ collapsed = false, className }: { collapsed?: boolean; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm">
        <svg viewBox="0 0 24 24" className="h-4.5 w-4.5 h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="4" width="6" height="6" rx="1.5" />
          <rect x="15" y="4" width="6" height="6" rx="1.5" />
          <rect x="9" y="14" width="6" height="6" rx="1.5" />
          <path d="M6 10v2a2 2 0 0 0 2 2h1" />
          <path d="M18 10v2a2 2 0 0 1-2 2h-1" />
        </svg>
      </div>
      {!collapsed && (
        <span className="text-[15px] font-semibold tracking-tight text-foreground">
          Flow<span className="text-primary">Forge</span>
        </span>
      )}
    </div>
  );
}
