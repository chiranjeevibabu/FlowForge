import { useMemo, useState } from "react";
import { Plus, Search } from "lucide-react";
import { NodeIcon } from "@/components/NodeIcon";
import { Input } from "@/components/ui";
import type { NodeCategory, NodeMetadata } from "@/types";
import { CATEGORY_STYLES, cn } from "@/utils";

const CATEGORY_ORDER: NodeCategory[] = ["trigger", "logic", "action", "transform"];

export function NodePalette({
  catalog,
  onAddNode,
}: {
  catalog: NodeMetadata[];
  onAddNode: (meta: NodeMetadata) => void;
}) {
  const [search, setSearch] = useState("");

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = catalog.filter(
      (item) =>
        !q ||
        item.name.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
    );
    return CATEGORY_ORDER.map((cat) => ({
      category: cat,
      items: filtered.filter((i) => i.category === cat),
    })).filter((g) => g.items.length > 0);
  }, [catalog, search]);

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-border bg-surface">
      <div className="border-b border-border p-3">
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Node Library
        </p>
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
          <Input
            placeholder="Search nodes..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-8 pl-8 text-xs"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-4">
        {grouped.length === 0 ? (
          <p className="py-6 text-center text-xs text-muted-foreground">No nodes match "{search}"</p>
        ) : (
          grouped.map(({ category, items }) => {
            const style = CATEGORY_STYLES[category];
            return (
              <div key={category} className="space-y-1.5">
                <p className="px-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {style.label}
                </p>
                {items.map((item) => (
                  <div
                    key={item.type}
                    draggable
                    onDragStart={(e) => {
                      e.dataTransfer.setData("application/flowforge-node", JSON.stringify(item));
                      e.dataTransfer.effectAllowed = "move";
                    }}
                    onClick={() => onAddNode(item)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onAddNode(item);
                      }
                    }}
                    className="group flex cursor-grab items-center gap-2.5 rounded-lg border border-transparent bg-muted/30 p-2 hover:border-border hover:bg-muted/80 active:cursor-grabbing transition-colors"
                  >
                    <div
                      className={cn(
                        "flex h-7 w-7 shrink-0 items-center justify-center rounded-md border",
                        style.bg,
                        style.text,
                        style.border
                      )}
                    >
                      <NodeIcon name={item.icon} className="h-3.5 w-3.5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium">{item.name}</p>
                      <p className="truncate text-[10px] text-muted-foreground">{item.description}</p>
                    </div>
                    <Plus className="h-3.5 w-3.5 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
                  </div>
                ))}
              </div>
            );
          })
        )}
      </div>

      <div className="border-t border-border p-3 text-[11px] text-muted-foreground">
        Drag a node onto the canvas or click to add it.
      </div>
    </aside>
  );
}
