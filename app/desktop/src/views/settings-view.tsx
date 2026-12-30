import {
  BadgeCheckIcon,
  FolderIcon,
  GlobeIcon,
  KeyRoundIcon,
  MailIcon,
  PaletteIcon,
  RefreshCwIcon,
  SearchIcon,
  SlidersHorizontalIcon,
  Trash2Icon,
} from "lucide-react";
import { useTheme } from "next-themes";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Spinner } from "@/components/ui/spinner";
import { PageHeader } from "@/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { emailState } from "@/lib/format";
import type { UpdaterState } from "@/hooks/use-updater";
import type {
  EmailConfig,
  EmailStatus,
  OutlookFolder,
  Status,
} from "@/lib/types";

const OFF_FOLDER = "__off__";

export function SettingsView({
  status,
  email,
  config,
  onConfigChange,
  addresses,
  addressesLoading,
  onLoadAddresses,
  folderOptions,
  foldersLoading,
  foldersError,
  onLoadFolders,
  onSetLoginMode,
  onOpenAccount,
  onOpenProcessEmails,
  updater,
  onCheckForUpdates,
  onInstallUpdate,
}: {
  status: Status | null;
  email: EmailStatus | null;
  config: EmailConfig;
  onConfigChange: (config: EmailConfig) => void;
  addresses: string[];
  addressesLoading: boolean;
  onLoadAddresses: () => void;
  folderOptions: OutlookFolder[];
  foldersLoading: boolean;
  foldersError: string;
  onLoadFolders: () => void;
  onSetLoginMode: (mode: string) => void;
  onOpenAccount: () => void;
  onOpenProcessEmails: () => void;
  updater: UpdaterState;
  onCheckForUpdates: () => void;
  onInstallUpdate: () => void;
}) {
  const { theme, setTheme } = useTheme();
  const state = emailState(email);
  const browserlessMode =
    (status?.login_mode || "browser") === "browserless";
  const replyTemplates =
    config.reply_templates?.length
      ? config.reply_templates
      : [
          {
            id: "default",
            name: "Default template",
            modules: [],
          },
        ];
  const themeItems = [
    { label: "Light", value: "light" },
    { label: "Dark", value: "dark" },
  ];
  const replyTemplateItems = replyTemplates.map((template) => ({
    label: template.name,
    value: template.id,
  }));
  const addressItems = addresses.map((address) => ({
    label: address,
    value: address,
  }));
  const replyFolderValue = config.reply_email_folder_id || OFF_FOLDER;
  const replyFolderItems = [
    { label: "Off", value: OFF_FOLDER },
    ...folderOptions.map((folder) => ({
      label: folder.path || folder.name || "Folder",
      value: folder.entry_id,
    })),
  ];
  if (
    config.reply_email_folder_id &&
    !replyFolderItems.some(
      (item) => item.value === config.reply_email_folder_id,
    )
  ) {
    replyFolderItems.push({
      label: config.reply_email_folder_name || "Saved folder",
      value: config.reply_email_folder_id,
    });
  }

  const updateProgress =
    updater.total && updater.total > 0
      ? Math.min(
          100,
          Math.round((updater.downloaded / updater.total) * 100),
        )
      : null;
  const updateTitle =
    updater.status === "checking"
      ? "Checking for updates"
      : updater.status === "available"
        ? "Update available"
        : updater.status === "downloading"
          ? "Downloading update"
          : updater.status === "installing"
            ? "Installing update"
            : updater.status === "error"
              ? "Couldn't check for updates"
              : "Up to date";
  const updateDescription =
    updater.status === "checking"
      ? "Looking for a newer version."
      : updater.status === "available"
        ? `Version ${updater.availableVersion} is ready to install. You have v${updater.currentVersion}.`
        : updater.status === "downloading"
          ? updateProgress != null
            ? `Downloading update… ${updateProgress}%`
            : "Downloading the update…"
          : updater.status === "installing"
            ? "Installing the update. gearless will restart when it finishes."
            : updater.status === "error"
              ? updater.error || "Could not check for updates."
              : `You're on the latest version (v${updater.currentVersion}).`;
  const updateBusy =
    updater.status === "checking" ||
    updater.status === "downloading" ||
    updater.status === "installing";

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Settings"
        description="Appearance, monitoring and local data."
      />

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose how gearless looks on this PC.</CardDescription>
        </CardHeader>
        <CardContent>
          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <PaletteIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Theme</ItemTitle>
              <ItemDescription>
                Use light or dark all the time.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Select
                items={themeItems}
                value={theme === "light" ? "light" : "dark"}
                onValueChange={(value) => {
                  if (value) setTheme(value);
                }}
              >
                <SelectTrigger className="w-full max-w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent align="end">
                  <SelectGroup>
                    <SelectLabel>Theme</SelectLabel>
                    {themeItems.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </ItemActions>
          </Item>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sign-in</CardTitle>
          <CardDescription>How gearless connects to GEARS.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <BadgeCheckIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>GEARS account</ItemTitle>
              <ItemDescription>
                {status?.credentials?.email_full ||
                  status?.credentials?.email ||
                  "Not signed in"}
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Button variant="outline" onClick={onOpenAccount}>
                Manage
              </Button>
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <GlobeIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Browserless sign-in</ItemTitle>
              <ItemDescription>
                Off by default. Turn on to use the Browserless API instead of
                browser sign-in.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Switch
                checked={browserlessMode}
                onCheckedChange={(checked) =>
                  onSetLoginMode(checked ? "browserless" : "browser")
                }
                aria-label="Browserless sign-in"
              />
            </ItemActions>
          </Item>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Automation</CardTitle>
          <CardDescription>Outlook automation for incoming NCD emails.</CardDescription>
          <CardAction>
            <StatusBadge tone={state.tone}>{state.text}</StatusBadge>
          </CardAction>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <SlidersHorizontalIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Start automation when gearless opens</ItemTitle>
              <ItemDescription>
                The monitor starts quietly in the background.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Switch
                checked={Boolean(config.auto_start)}
                onCheckedChange={(checked) =>
                  onConfigChange({ ...config, auto_start: checked })
                }
                aria-label="Start automation when gearless opens"
              />
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <KeyRoundIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Auto sign in on launch</ItemTitle>
              <ItemDescription>
                Use the saved credentials when the GEARS token has expired.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Switch
                checked={Boolean(config.auto_login)}
                onCheckedChange={(checked) =>
                  onConfigChange({ ...config, auto_login: checked })
                }
                aria-label="Auto sign in on launch"
              />
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <MailIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Watch email</ItemTitle>
              <ItemDescription>
                Only mail sent to this address is checked.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Select
                items={addressItems}
                value={config.gears_email || undefined}
                onValueChange={(value) => {
                  if (value) onConfigChange({ ...config, gears_email: value });
                }}
                onOpenChange={(open) => {
                  if (open) onLoadAddresses();
                }}
              >
                <SelectTrigger
                  className="w-full max-w-56"
                  aria-label="Watch email"
                >
                  <SelectValue placeholder="Select an email" />
                </SelectTrigger>
                <SelectContent align="end">
                  <SelectGroup>
                    <SelectLabel>Email addresses</SelectLabel>
                    {addressesLoading ? (
                      <SelectItem value="__loading" disabled>
                        <Spinner className="size-3.5" />
                        Loading addresses...
                      </SelectItem>
                    ) : null}
                    {addressItems.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                    {!addressesLoading && addressItems.length === 0 ? (
                      <SelectItem value="__empty" disabled>
                        No addresses found
                      </SelectItem>
                    ) : null}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <MailIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Default email template</ItemTitle>
              <ItemDescription>
                Used for new replies in Mailing.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Select
                items={replyTemplateItems}
                value={
                  config.default_reply_template || replyTemplates[0].id
                }
                onValueChange={(value) => {
                  if (value)
                    onConfigChange({
                      ...config,
                      default_reply_template: value,
                    });
                }}
              >
                <SelectTrigger
                  className="w-full max-w-48"
                  aria-label="Default email template"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent align="end">
                  <SelectGroup>
                    <SelectLabel>Templates</SelectLabel>
                    {replyTemplateItems.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <SearchIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Scan emails</ItemTitle>
              <ItemDescription>
                Scan a date range and choose which matching emails to check.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Button variant="outline" onClick={onOpenProcessEmails}>
                Start
              </Button>
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <Trash2Icon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>Move Okta verification email to trash</ItemTitle>
              <ItemDescription>
                Move the Okta one-time code email to Deleted Items after it is
                read.
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Switch
                checked={Boolean(config.move_okta_email_to_trash)}
                onCheckedChange={(checked) =>
                  onConfigChange({
                    ...config,
                    move_okta_email_to_trash: checked,
                  })
                }
                aria-label="Move Okta verification email to trash"
              />
            </ItemActions>
          </Item>

          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <FolderIcon />
            </ItemMedia>
            <ItemContent className="min-w-0">
              <ItemTitle>Move checked email to folder</ItemTitle>
              <ItemDescription>
                {foldersError && !foldersLoading
                  ? "Could not load folders. Make sure classic Outlook is open."
                  : "Move the checked email here after a reply is sent. Off keeps it in place."}
              </ItemDescription>
            </ItemContent>
            <ItemActions>
              <Select
                items={replyFolderItems}
                value={replyFolderValue}
                onValueChange={(value) => {
                  if (!value) return;
                  if (value === OFF_FOLDER) {
                    onConfigChange({
                      ...config,
                      reply_email_folder_id: "",
                      reply_email_folder_store_id: "",
                      reply_email_folder_name: "",
                    });
                    return;
                  }
                  const folder = folderOptions.find(
                    (item) => item.entry_id === value,
                  );
                  onConfigChange({
                    ...config,
                    reply_email_folder_id: value,
                    reply_email_folder_store_id: folder?.store_id || "",
                    reply_email_folder_name:
                      folder?.path || folder?.name || "",
                  });
                }}
                onOpenChange={(open) => {
                  if (open) onLoadFolders();
                }}
              >
                <SelectTrigger
                  className="w-52"
                  aria-label="Move checked email to folder"
                >
                  <SelectValue placeholder="Off" />
                </SelectTrigger>
                <SelectContent align="end">
                  <SelectGroup>
                    <SelectLabel>Folders</SelectLabel>
                    {replyFolderItems.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                    {foldersLoading ? (
                      <SelectItem value="__loading" disabled>
                        <Spinner className="size-3.5" />
                        Loading folders...
                      </SelectItem>
                    ) : null}
                    {!foldersLoading &&
                    foldersError &&
                    folderOptions.length === 0 ? (
                      <SelectItem value="__folders_error" disabled>
                        Could not load folders
                      </SelectItem>
                    ) : null}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </ItemActions>
          </Item>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Update</CardTitle>
          <CardDescription>Keep gearless up to date.</CardDescription>
        </CardHeader>
        <CardContent>
          <Item variant="outline">
            <ItemMedia variant="icon" className="self-center!">
              <RefreshCwIcon />
            </ItemMedia>
            <ItemContent>
              <ItemTitle>{updateTitle}</ItemTitle>
              <ItemDescription>{updateDescription}</ItemDescription>
            </ItemContent>
            <ItemActions>
              {updater.status === "available" ? (
                <Button onClick={onInstallUpdate}>Update now</Button>
              ) : updateBusy ? (
                <Button variant="outline" disabled>
                  <Spinner />
                  {updater.status === "checking" ? "Checking..." : "Updating..."}
                </Button>
              ) : (
                <Button variant="outline" onClick={onCheckForUpdates}>
                  Check for updates
                </Button>
              )}
            </ItemActions>
          </Item>
        </CardContent>
      </Card>

    </div>
  );
}
