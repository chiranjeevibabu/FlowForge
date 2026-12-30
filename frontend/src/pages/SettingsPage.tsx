import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Building2, Lock, Moon, Palette, Save, Sun, User as UserIcon } from "lucide-react";
import { toast } from "sonner";
import { Button, Card, Input, Label, PageHeader, Select, Textarea } from "@/components/ui";
import { api } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import { useThemeStore } from "@/stores/themeStore";
import { cn, extractApiError } from "@/utils";

const COLORS = ["#6366f1", "#8b5cf6", "#0ea5e9", "#10b981", "#f59e0b", "#ec4899"];

export function SettingsPage() {
  const { user, workspace, setUser, setWorkspace } = useAuthStore();
  const { theme, setTheme, sidebarCollapsed, setSidebarCollapsed } = useThemeStore();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [avatarColor, setAvatarColor] = useState(user?.avatar_color || "#6366f1");
  const [emailNotifs, setEmailNotifs] = useState(Boolean(user?.email_notifications));

  const [wsName, setWsName] = useState(workspace?.name || "");
  const [wsDesc, setWsDesc] = useState(workspace?.description || "");
  const [wsTimezone, setWsTimezone] = useState(workspace?.timezone || "UTC");
  const [wsTimeout, setWsTimeout] = useState(workspace?.default_timeout_seconds || 60);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      setAvatarColor(user.avatar_color);
      setEmailNotifs(user.email_notifications);
    }
    if (workspace) {
      setWsName(workspace.name);
      setWsDesc(workspace.description || "");
      setWsTimezone(workspace.timezone);
      setWsTimeout(workspace.default_timeout_seconds);
    }
  }, [user, workspace]);

  const profileMut = useMutation({
    mutationFn: () =>
      api.updateProfile({
        full_name: fullName.trim(),
        avatar_color: avatarColor,
        theme_preference: theme,
        compact_sidebar: sidebarCollapsed,
        email_notifications: emailNotifs,
      }),
    onSuccess: (updated) => {
      setUser(updated);
      toast.success("Profile & preferences saved");
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const wsMut = useMutation({
    mutationFn: () =>
      api.updateWorkspace({
        name: wsName.trim(),
        description: wsDesc.trim(),
        timezone: wsTimezone,
        default_timeout_seconds: Number(wsTimeout),
      }),
    onSuccess: (updated) => {
      setWorkspace(updated);
      toast.success("Workspace settings updated");
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const pwMut = useMutation({
    mutationFn: () => api.changePassword({ current_password: currentPassword, new_password: newPassword }),
    onSuccess: () => {
      setCurrentPassword("");
      setNewPassword("");
      toast.success("Password changed successfully");
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  return (
    <div className="space-y-6 max-w-4xl">
      <PageHeader
        title="Settings"
        description="Manage your profile, appearance, workspace defaults, and account security."
      />

      {/* Profile */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2 border-b border-border pb-3">
          <UserIcon className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Profile</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="s-name">Full Name</Label>
            <Input id="s-name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="s-email">Email</Label>
            <Input id="s-email" value={user?.email || ""} disabled />
          </div>
        </div>
        <div className="space-y-2">
          <Label>Avatar Color</Label>
          <div className="flex items-center gap-2">
            {COLORS.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setAvatarColor(c)}
                className={cn(
                  "h-7 w-7 rounded-full transition-transform",
                  avatarColor === c && "ring-2 ring-ring ring-offset-2 ring-offset-surface scale-110"
                )}
                style={{ backgroundColor: c }}
                aria-label={`Choose color ${c}`}
              />
            ))}
          </div>
        </div>
        <label className="flex items-center justify-between rounded-lg border border-border p-3 cursor-pointer">
          <div>
            <p className="text-xs font-medium">Notification alerts</p>
            <p className="text-[11px] text-muted-foreground">Receive workflow failure and alert notifications.</p>
          </div>
          <input
            type="checkbox"
            checked={emailNotifs}
            onChange={(e) => setEmailNotifs(e.target.checked)}
            className="h-4 w-4 accent-primary"
          />
        </label>
        <div className="flex justify-end">
          <Button onClick={() => profileMut.mutate()} isLoading={profileMut.isPending}>
            <Save className="h-3.5 w-3.5" />
            Save Profile
          </Button>
        </div>
      </Card>

      {/* Appearance */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2 border-b border-border pb-3">
          <Palette className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Appearance</h2>
        </div>
        <div className="grid grid-cols-2 gap-3 max-w-md">
          <button
            type="button"
            onClick={() => setTheme("light")}
            className={cn(
              "flex items-center gap-2.5 rounded-xl border p-3.5 text-left transition-colors",
              theme === "light" ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50"
            )}
          >
            <Sun className="h-4 w-4" />
            <div>
              <p className="text-xs font-semibold">Light Mode</p>
              <p className="text-[10px] text-muted-foreground">Clean daylight surface</p>
            </div>
          </button>
          <button
            type="button"
            onClick={() => setTheme("dark")}
            className={cn(
              "flex items-center gap-2.5 rounded-xl border p-3.5 text-left transition-colors",
              theme === "dark" ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50"
            )}
          >
            <Moon className="h-4 w-4" />
            <div>
              <p className="text-xs font-semibold">Dark Mode</p>
              <p className="text-[10px] text-muted-foreground">Linear-inspired studio</p>
            </div>
          </button>
        </div>
        <label className="flex items-center justify-between rounded-lg border border-border p-3 cursor-pointer">
          <div>
            <p className="text-xs font-medium">Compact Sidebar</p>
            <p className="text-[11px] text-muted-foreground">Collapse navigation rail to icons only.</p>
          </div>
          <input
            type="checkbox"
            checked={sidebarCollapsed}
            onChange={(e) => setSidebarCollapsed(e.target.checked)}
            className="h-4 w-4 accent-primary"
          />
        </label>
      </Card>

      {/* Workspace */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2 border-b border-border pb-3">
          <Building2 className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Workspace</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="ws-name">Workspace Name</Label>
            <Input id="ws-name" value={wsName} onChange={(e) => setWsName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ws-tz">Default Timezone</Label>
            <Select id="ws-tz" value={wsTimezone} onChange={(e) => setWsTimezone(e.target.value)}>
              <option value="UTC">UTC</option>
              <option value="America/New_York">America/New_York</option>
              <option value="America/Los_Angeles">America/Los_Angeles</option>
              <option value="Europe/London">Europe/London</option>
              <option value="Asia/Kolkata">Asia/Kolkata</option>
              <option value="Asia/Tokyo">Asia/Tokyo</option>
            </Select>
          </div>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="ws-desc">Description</Label>
          <Textarea id="ws-desc" value={wsDesc} onChange={(e) => setWsDesc(e.target.value)} />
        </div>
        <div className="space-y-1.5 max-w-xs">
          <Label htmlFor="ws-timeout">Execution Timeout (seconds, 5–300)</Label>
          <Input
            id="ws-timeout"
            type="number"
            min={5}
            max={300}
            value={wsTimeout}
            onChange={(e) => setWsTimeout(Number(e.target.value))}
          />
        </div>
        <div className="flex justify-end">
          <Button onClick={() => wsMut.mutate()} isLoading={wsMut.isPending}>
            <Save className="h-3.5 w-3.5" />
            Save Workspace
          </Button>
        </div>
      </Card>

      {/* Password Security */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2 border-b border-border pb-3">
          <Lock className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Security</h2>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (newPassword.length < 8) {
              toast.error("New password must be at least 8 characters.");
              return;
            }
            pwMut.mutate();
          }}
          className="grid grid-cols-1 gap-4 sm:grid-cols-2"
        >
          <div className="space-y-1.5">
            <Label htmlFor="cur-pw">Current Password</Label>
            <Input
              id="cur-pw"
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="new-pw">New Password</Label>
            <Input
              id="new-pw"
              type="password"
              placeholder="Min. 8 characters"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </div>
          <div className="sm:col-span-2 flex justify-end">
            <Button type="submit" variant="secondary" isLoading={pwMut.isPending}>
              Update Password
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
