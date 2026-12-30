import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Eye, LayoutTemplate, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { NodeIcon, getNodeCategory, getNodeIconName } from "@/components/NodeIcon";
import { Badge, Button, Card, Modal, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/services/api";
import type { WorkflowTemplate } from "@/types";
import { CATEGORY_STYLES, cn, extractApiError } from "@/utils";

export function TemplatesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [preview, setPreview] = useState<WorkflowTemplate | null>(null);

  const { data: templates = [], isLoading } = useQuery({
    queryKey: ["templates"],
    queryFn: api.listTemplates,
  });

  const useTemplateMut = useMutation({
    mutationFn: (id: string) => api.useTemplate(id),
    onSuccess: (wf) => {
      queryClient.invalidateQueries({ queryKey: ["workflows"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      toast.success(`Created "${wf.name}" from template`);
      setPreview(null);
      navigate(`/workflows/${wf.id}`);
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Workflow Templates"
        description="Launch production-ready automation patterns in one click and customize them in the visual editor."
      />

      {isLoading ? (
        <div className="flex h-48 items-center justify-center">
          <Spinner />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {templates.map((tpl) => (
            <Card key={tpl.id} className="flex flex-col justify-between p-5 hover:border-primary/40 transition-colors">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-primary/20 bg-primary/10 text-primary">
                      <LayoutTemplate className="h-4 w-4" />
                    </div>
                    <div>
                      <h3 className="text-sm font-semibold">{tpl.name}</h3>
                      <p className="text-[11px] text-muted-foreground">
                        {tpl.category} · {tpl.node_count} nodes
                      </p>
                    </div>
                  </div>
                  <Badge className="bg-muted text-muted-foreground border-border">{tpl.difficulty}</Badge>
                </div>

                <p className="mt-3 text-xs leading-relaxed text-muted-foreground">{tpl.description}</p>

                {/* Node flow pills preview */}
                <div className="mt-4 flex flex-wrap items-center gap-1.5">
                  {tpl.definition.nodes.map((node, i) => {
                    const ntype = node.data.nodeType;
                    const cat = getNodeCategory(ntype);
                    const style = CATEGORY_STYLES[cat];
                    return (
                      <div key={node.id} className="flex items-center gap-1.5">
                        <span
                          className={cn(
                            "inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[10px] font-medium",
                            style.bg,
                            style.text,
                            style.border
                          )}
                        >
                          <NodeIcon name={getNodeIconName(ntype)} className="h-3 w-3" />
                          {node.data.label}
                        </span>
                        {i < tpl.definition.nodes.length - 1 && (
                          <ArrowRight className="h-3 w-3 text-muted-foreground/60" />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between border-t border-border pt-3.5">
                <div className="flex flex-wrap gap-1">
                  {tpl.tags.map((t) => (
                    <span key={t} className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                      #{t}
                    </span>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="sm" onClick={() => setPreview(tpl)}>
                    <Eye className="h-3.5 w-3.5" />
                    Preview
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => useTemplateMut.mutate(tpl.id)}
                    isLoading={useTemplateMut.isPending}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Use Template
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={!!preview}
        onClose={() => setPreview(null)}
        title={preview?.name || "Template Preview"}
        description={preview?.description}
        maxWidth="max-w-2xl"
      >
        {preview && (
          <div className="space-y-4">
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Included Steps</p>
              {preview.definition.nodes.map((node, idx) => {
                const cat = getNodeCategory(node.data.nodeType);
                const style = CATEGORY_STYLES[cat];
                return (
                  <div key={node.id} className="flex items-start gap-3 rounded-lg border border-border bg-muted/30 p-3">
                    <span className="mt-0.5 font-mono text-[11px] text-muted-foreground">0{idx + 1}</span>
                    <div
                      className={cn(
                        "flex h-7 w-7 shrink-0 items-center justify-center rounded-md border",
                        style.bg,
                        style.text,
                        style.border
                      )}
                    >
                      <NodeIcon name={getNodeIconName(node.data.nodeType)} className="h-3.5 w-3.5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-semibold">{node.data.label}</p>
                      <p className="text-[11px] font-mono text-muted-foreground">{node.data.nodeType}</p>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setPreview(null)}>
                Close
              </Button>
              <Button
                onClick={() => useTemplateMut.mutate(preview.id)}
                isLoading={useTemplateMut.isPending}
              >
                Create Workflow from Template
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
