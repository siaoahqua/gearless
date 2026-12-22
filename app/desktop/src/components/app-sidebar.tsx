import {
  BotIcon,
  History,
  LayoutGrid,
  LogInIcon,
  LogOutIcon,
  Search,
  Settings,
  type LucideIcon,
} from "lucide-react";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { connectionState, initialsFromEmail } from "@/lib/format";
import type { EmailStatus, Status, View } from "@/lib/types";

const NAV: { view: View; label: string; icon: LucideIcon }[] = [
  { view: "dashboard", label: "Dashboard", icon: LayoutGrid },
  { view: "automation", label: "Automation", icon: BotIcon },
  { view: "search", label: "Search", icon: Search },
  { view: "history", label: "History", icon: History },
  { view: "settings", label: "Settings", icon: Settings },
];

export function AppSidebar({
  view,
  reviewCount,
  status,
  email,
  onNavigate,
  onOpenAccount,
}: {
  view: View;
  reviewCount: number;
  status: Status | null;
  email: EmailStatus | null;
  onNavigate: (view: View) => void;
  onOpenAccount: () => void;
}) {
  const creds = status?.credentials || {};
  const address = creds.email_full || creds.email || "";
  const connection = connectionState(status, email);
  const signedIn = Boolean(status?.token?.valid);

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <div className="flex h-12 items-center gap-2 px-3 select-none group-data-[collapsible=icon]:size-8 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:p-0">
          <img
            src="/gearless-icon.png"
            alt=""
            className="size-8 shrink-0 rounded-lg object-contain"
          />
          <div className="grid flex-1 text-left text-sm leading-normal group-data-[collapsible=icon]:hidden">
            <span className="font-semibold">gearless</span>
          </div>
        </div>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Application</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {NAV.map((item) => {
                const Icon = item.icon;
                return (
                  <SidebarMenuItem key={item.view}>
                    <SidebarMenuButton
                      isActive={view === item.view}
                      onClick={() => onNavigate(item.view)}
                    >
                      <Icon />
                      <span>{item.label}</span>
                    </SidebarMenuButton>
                    {item.view === "automation" && reviewCount > 0 ? (
                      <SidebarMenuBadge>{reviewCount}</SidebarMenuBadge>
                    ) : null}
                  </SidebarMenuItem>
                );
              })}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton
                  size="lg"
                  aria-label="GEARS account"
                >
                  <Avatar className="size-8 rounded-full">
                    <AvatarFallback className="rounded-full">
                      {initialsFromEmail(address)}
                    </AvatarFallback>
                  </Avatar>
                  <div className="grid flex-1 text-left text-sm leading-tight">
                    <span className="truncate font-medium">
                      {address || "GEARS account"}
                    </span>
                    <span className="truncate text-xs text-muted-foreground">
                      {connection.text}
                    </span>
                  </div>
                </SidebarMenuButton>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                side="top"
                align="start"
                className="w-(--radix-dropdown-menu-trigger-width) min-w-56"
              >
                <DropdownMenuLabel className="font-normal">
                  <div className="flex flex-col gap-0.5">
                    <span className="text-xs font-medium text-muted-foreground">
                      Signed in as
                    </span>
                    <span className="truncate text-sm font-medium">
                      {address || "Not signed in"}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {connection.text}
                    </span>
                  </div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={onOpenAccount}>
                  {signedIn ? <LogOutIcon /> : <LogInIcon />}
                  {signedIn ? "Sign out" : "Sign in"}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
    </Sidebar>
  );
}
