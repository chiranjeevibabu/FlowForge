import {
  Bell,
  Clock,
  GitBranch,
  GitMerge,
  Globe,
  Mail,
  Play,
  Route,
  Timer,
  Variable,
  Wand2,
  Webhook,
  Workflow,
  type LucideProps,
} from "lucide-react";

const ICON_MAP: Record<string, React.ComponentType<LucideProps>> = {
  Play,
  Webhook,
  Clock,
  GitBranch,
  Route,
  GitMerge,
  Globe,
  Mail,
  Bell,
  Timer,
  Variable,
  Wand2,
};

export function NodeIcon({ name, className }: { name: string; className?: string }) {
  const Icon = ICON_MAP[name] || Workflow;
  return <Icon className={className} />;
}

export function getNodeIconName(nodeType: string): string {
  const map: Record<string, string> = {
    manual_trigger: "Play",
    webhook_trigger: "Webhook",
    scheduled_trigger: "Clock",
    if_else: "GitBranch",
    switch: "Route",
    merge: "GitMerge",
    http_request: "Globe",
    email: "Mail",
    notification: "Bell",
    delay: "Timer",
    set_variable: "Variable",
    transform_data: "Wand2",
  };
  return map[nodeType] || "Workflow";
}

export function getNodeCategory(nodeType: string): "trigger" | "logic" | "action" | "transform" {
  if (["manual_trigger", "webhook_trigger", "scheduled_trigger"].includes(nodeType)) return "trigger";
  if (["if_else", "switch", "merge"].includes(nodeType)) return "logic";
  if (["set_variable", "transform_data"].includes(nodeType)) return "transform";
  return "action";
}
