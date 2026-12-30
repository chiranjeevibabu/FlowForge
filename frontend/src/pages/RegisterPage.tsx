import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowRight, Building2, Lock, Mail, User } from "lucide-react";
import { toast } from "sonner";
import { Logo } from "@/components/Logo";
import { Button, Input, Label } from "@/components/ui";
import { api } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import { extractApiError } from "@/utils";

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters"),
  email: z.string().email("Enter a valid email address"),
  workspace_name: z.string().max(120).optional(),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type RegisterForm = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
  });

  const onSubmit = async (values: RegisterForm) => {
    setServerError(null);
    try {
      const res = await api.register({
        ...values,
        workspace_name: values.workspace_name?.trim() || undefined,
      });
      setSession(res);
      toast.success("Workspace created! Welcome to FlowForge.");
      navigate("/");
    } catch (err) {
      setServerError(extractApiError(err, "Unable to create account."));
    }
  };

  return (
    <div className="flex min-h-screen bg-background">
      <div className="hidden lg:flex lg:w-[46%] flex-col justify-between border-r border-border bg-surface p-10">
        <Logo />
        <div className="space-y-5">
          <h1 className="text-3xl font-semibold tracking-tight leading-tight">
            Launch your isolated automation workspace in seconds.
          </h1>
          <p className="text-sm leading-relaxed text-muted-foreground max-w-md">
            Every workspace comes with encrypted credential storage, full workflow versioning, webhook endpoints, cron scheduling, and real-time execution history.
          </p>
        </div>
        <p className="text-xs text-muted-foreground">FlowForge Automation Platform</p>
      </div>

      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-sm space-y-6">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Create your account</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Get started with FlowForge for free.
            </p>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {serverError && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2.5 text-xs text-rose-600 dark:text-rose-400">
                {serverError}
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="full_name">Full name</Label>
              <div className="relative">
                <User className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input id="full_name" placeholder="Ada Lovelace" className="pl-9" {...register("full_name")} />
              </div>
              {errors.full_name && <p className="text-[11px] text-rose-500">{errors.full_name.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="email">Work email</Label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input id="email" type="email" placeholder="ada@company.com" className="pl-9" {...register("email")} />
              </div>
              {errors.email && <p className="text-[11px] text-rose-500">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="workspace_name">Workspace name (optional)</Label>
              <div className="relative">
                <Building2 className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input id="workspace_name" placeholder="Engineering Ops" className="pl-9" {...register("workspace_name")} />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input id="password" type="password" placeholder="Min. 8 characters" className="pl-9" {...register("password")} />
              </div>
              {errors.password && <p className="text-[11px] text-rose-500">{errors.password.message}</p>}
            </div>

            <Button type="submit" className="w-full" isLoading={isSubmitting}>
              Create account
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>

          <p className="text-center text-xs text-muted-foreground">
            Already have an account?{" "}
            <Link to="/login" className="font-medium text-primary hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
