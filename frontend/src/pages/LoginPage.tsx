import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowRight, Lock, Mail, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Logo } from "@/components/Logo";
import { Button, Input, Label } from "@/components/ui";
import { api } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import { extractApiError } from "@/utils";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginForm = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginForm) => {
    setServerError(null);
    try {
      const res = await api.login(values);
      setSession(res);
      toast.success(`Welcome back, ${res.user.full_name.split(" ")[0]}!`);
      navigate("/");
    } catch (err) {
      setServerError(extractApiError(err, "Invalid email or password."));
    }
  };

  return (
    <div className="flex min-h-screen bg-background">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:w-[46%] flex-col justify-between border-r border-border bg-surface p-10">
        <Logo />
        <div className="space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
            <Sparkles className="h-3.5 w-3.5" />
            Real-time Visual Automation Engine
          </div>
          <h1 className="text-3xl font-semibold tracking-tight leading-tight">
            Build, connect, and monitor automation workflows without the boilerplate.
          </h1>
          <p className="text-sm leading-relaxed text-muted-foreground max-w-md">
            Design multi-branch pipelines with drag-and-drop nodes, encrypted credentials, SSRF-safe HTTP requests, scheduled triggers, and live WebSocket execution telemetry.
          </p>
          <div className="grid grid-cols-3 gap-3 pt-2 max-w-md">
            {[
              { label: "Node Types", value: "12" },
              { label: "Live Telemetry", value: "WS" },
              { label: "Secrets", value: "Fernet" },
            ].map((item) => (
              <div key={item.label} className="rounded-lg border border-border bg-muted/40 p-3">
                <p className="text-lg font-semibold font-mono">{item.value}</p>
                <p className="text-[11px] text-muted-foreground">{item.label}</p>
              </div>
            ))}
          </div>
        </div>
        <p className="text-xs text-muted-foreground">FlowForge Automation Platform</p>
      </div>

      {/* Right Form Panel */}
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-sm space-y-6">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Sign in</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Enter your credentials to access your FlowForge workspace.
            </p>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {serverError && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2.5 text-xs text-rose-600 dark:text-rose-400">
                {serverError}
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@company.com"
                  className="pl-9"
                  {...register("email")}
                />
              </div>
              {errors.email && <p className="text-[11px] text-rose-500">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="••••••••"
                  className="pl-9"
                  {...register("password")}
                />
              </div>
              {errors.password && <p className="text-[11px] text-rose-500">{errors.password.message}</p>}
            </div>

            <Button type="submit" className="w-full" isLoading={isSubmitting}>
              Sign in
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>

          <p className="text-center text-xs text-muted-foreground">
            Don&apos;t have an account?{" "}
            <Link to="/register" className="font-medium text-primary hover:underline">
              Create workspace
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
