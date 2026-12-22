import { useState } from "react";
import {
  ChevronDownIcon,
  KeyRoundIcon,
  PauseIcon,
  PlayIcon,
  PlusIcon,
  RefreshCwIcon,
  ScanLineIcon,
  Trash2Icon,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { StatusBadge } from "@/components/status-badge";
import { ReviewView } from "@/views/review-view";
import { SenderView } from "@/views/sender-view";
import { activityEvents } from "@/lib/activity";
import {
  emailState,
  formatTime,
  scanTime,
  statusLabel,
  statusTone,
} from "@/lib/format";
import type {
  EmailConfig,
  EmailReply,
  EmailStatus,
  EmailTemplate,
  HistoryItem,
  ReplyModule,
  ReplyTemplate,
  ReviewItem,
  Status,
  View,
} from "@/lib/types";

const DEFAULT_MAPPINGS = [
  { label: "NRIC", key: "NRIC" },
  { label: "VRN", key: "VRN" },
  { label: "UEN", key: "UEN" },
  { label: "FIN", key: "FIN" },
  { label: "Workpass", key: "WORKPASS" },
];

const DEFAULT_REPLY_MODULES: ReplyModule[] = [
  { key: "current_insurer", label: "Current Insurer" },
  { key: "current_ncd", label: "Current NCD" },
  { key: "renewal_ncd", label: "Renewal NCD" },
  { key: "ncd_protection", label: "NCD Protection" },
  {
    key: "accidents_past_3_years",
    label: "No. of accidents past 3 years",
  },
  {
    key: "accidents_past_5_years",
    label: "No. of accidents past 5 years",
  },
  {
    key: "total_claim_amount_past_3_years",
    label: "Total claim amount past 3 years",
  },
  {
    key: "total_claim_amount_past_5_years",
    label: "Total claim amount past 5 years",
  },
  { key: "claims_last_3_years", label: "Claims last 3 years" },
  { key: "claims_last_5_years", label: "Claims last 5 years" },
  {
    key: "accident_reports_last_3_years",
    label: "Accident Report last 3 years",
  },
  {
    key: "accident_reports_last_5_years",
    label: "Accident Report last 5 years",
  },
  { key: "policy", label: "Policy / Vehicle details" },
];

const DEFAULT_REPLY_TEMPLATES: ReplyTemplate[] = [
  {
    id: "default",
    name: "Default template",
    modules: [
      "current_insurer",
      "current_ncd",
      "renewal_ncd",
      "ncd_protection",
      "accidents_past_3_years",
      "total_claim_amount_past_3_years",
    ],
  },
];

function FilterTemplateCard({
  template,
  index,
  canDelete,
  onChange,
  onDelete,
}: {
  template: EmailTemplate;
  index: number;
  canDelete: boolean;
  onChange: (template: EmailTemplate) => void;
  onDelete: () => void;
}) {
  const [open, setOpen] = useState(false);

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <Card className="gap-0 overflow-hidden py-0">
        <CardHeader className="flex flex-row items-center gap-3 px-6 py-3">
          <div className="min-w-0 flex-1">
            <CollapsibleTrigger asChild>
              <button type="button" className="flex w-full items-center text-left">
                <div className="truncate font-medium">
                  {template.subject_filter || "No subject set"}
                </div>
              </button>
            </CollapsibleTrigger>
          </div>
          <CollapsibleTrigger asChild>
            <button
              type="button"
              className="flex size-7 shrink-0 items-center justify-center text-muted-foreground outline-none"
              aria-label={open ? "Collapse template" : "Expand template"}
            >
              <ChevronDownIcon
                className={`size-4 transition-transform duration-200 ${
                  open ? "rotate-180" : ""
                }`}
              />
            </button>
          </CollapsibleTrigger>
        </CardHeader>

        <CollapsibleContent>
          <CardContent className="flex flex-col gap-5 border-t pt-5 pb-5">
            <Field>
              <FieldLabel htmlFor={`template-subject-${index}`}>
                Subject contains
              </FieldLabel>
              <Input
                id={`template-subject-${index}`}
                value={template.subject_filter}
                onChange={(event) =>
                  onChange({
                    ...template,
                    name: event.target.value,
                    subject_filter: event.target.value,
                  })
                }
                placeholder="NCD CHECK"
              />
              <FieldDescription>
                NRIC, FIN, UEN, Workpass and VRN are detected automatically in
                the subject and body.
              </FieldDescription>
            </Field>

            {canDelete ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="w-fit text-destructive"
                onClick={onDelete}
              >
                <Trash2Icon />
                Delete template
              </Button>
            ) : null}
          </CardContent>
        </CollapsibleContent>
      </Card>
    </Collapsible>
  );
}

function ReplyTemplateCard({
  template,
  index,
  modules,
  canDelete,
  onChange,
  onDelete,
}: {
  template: ReplyTemplate;
  index: number;
  modules: ReplyModule[];
  canDelete: boolean;
  onChange: (template: ReplyTemplate) => void;
  onDelete: () => void;
}) {
  const [open, setOpen] = useState(false);
  const selected = template.modules || [];

  const toggleModule = (key: string, checked: boolean) => {
    const next = checked
      ? Array.from(new Set([...selected, key]))
      : selected.filter((item) => item !== key);
    onChange({ ...template, modules: next });
  };

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <Card className="gap-0 overflow-hidden py-0">
        <CardHeader className="flex flex-row items-center gap-3 px-6 py-3">
          <div className="min-w-0 flex-1">
            <CollapsibleTrigger asChild>
              <button type="button" className="flex w-full items-center text-left">
                <div className="truncate font-medium">
                  {template.name || `Template ${index + 1}`}
                </div>
              </button>
            </CollapsibleTrigger>
          </div>
          <CollapsibleTrigger asChild>
            <button
              type="button"
              className="flex size-7 shrink-0 items-center justify-center text-muted-foreground outline-none"
              aria-label={open ? "Collapse template" : "Expand template"}
            >
              <ChevronDownIcon
                className={`size-4 transition-transform duration-200 ${
                  open ? "rotate-180" : ""
                }`}
              />
            </button>
          </CollapsibleTrigger>
        </CardHeader>

        <CollapsibleContent>
          <CardContent className="flex flex-col gap-5 border-t pt-5 pb-5">
            <Field>
              <FieldLabel htmlFor={`reply-template-name-${index}`}>
                Template name
              </FieldLabel>
              <Input
                id={`reply-template-name-${index}`}
                value={template.name}
                onChange={(event) =>
                  onChange({ ...template, name: event.target.value })
                }
                placeholder={`Template ${index + 1}`}
              />
            </Field>

            <div>
              <h3 className="mb-3 text-sm font-medium">Modules</h3>
              <div className="grid gap-3 rounded-md border bg-muted/30 p-4 sm:grid-cols-2">
                {modules.map((module) => (
                  <label
                    key={module.key}
                    className="flex cursor-pointer items-center gap-2 text-sm"
                  >
                    <Checkbox
                      checked={selected.includes(module.key)}
                      onCheckedChange={(value) =>
                        toggleModule(module.key, Boolean(value))
                      }
                    />
                    <span>{module.label}</span>
                  </label>
                ))}
              </div>
            </div>

            {canDelete ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="w-fit text-destructive"
                onClick={onDelete}
              >
                <Trash2Icon />
                Delete template
              </Button>
            ) : null}
          </CardContent>
        </CollapsibleContent>
      </Card>
    </Collapsible>
  );
}

export function AutomationView({
  status,
  email,
  jobLogs,
  reviewItems,
  replies,
  emailHistory,
  tab,
  onTabChange,
  reviewFilter,
  onReviewFilterChange,
  onOpenCase,
  onComplete,
  onDismiss,
  onNavigate,
  onToggleMonitor,
  onScanNow,
  onSyncOutlook,
  onStartLogin,
  onSendReply,
  onDismissReply,
  onRenderReplyTemplate,
  onEditReplyBody,
  onSaveReplyBody,
  config,
  onConfigChange,
}: {
  status: Status | null;
  email: EmailStatus | null;
  jobLogs: { time?: string; message?: string }[];
  reviewItems: ReviewItem[];
  replies: EmailReply[];
  emailHistory: HistoryItem[];
  tab: string;
  onTabChange: (value: string) => void;
  reviewFilter: string;
  onReviewFilterChange: (value: string) => void;
  onOpenCase: (id: number) => void;
  onComplete: (id: number) => void;
  onDismiss: (id: number) => void;
  onNavigate: (view: View) => void;
  onToggleMonitor: () => void;
  onScanNow: () => void;
  onSyncOutlook: () => void;
  onStartLogin: () => void;
  onSendReply: (reply: EmailReply) => void;
  onDismissReply: (reply: EmailReply) => void;
  onRenderReplyTemplate: (replyId: number, templateId: string) => void;
  onEditReplyBody: (replyId: number, body: string) => void;
  onSaveReplyBody: (replyId: number, body: string) => void;
  config: EmailConfig;
  onConfigChange: (config: EmailConfig) => void;
}) {
  const [chartHours, setChartHours] = useState("12");
  const [hoveredHour, setHoveredHour] = useState<number | null>(null);
  const state = emailState(email);
  const events = activityEvents(email, jobLogs);
  const tokenValid = status?.token?.valid ?? true;
  const loginRequired = Boolean(
    email?.login_required || (!tokenValid && status?.token?.exists),
  );

  const parts: string[] = [];
  if (email?.last_scan) parts.push(`Last scan ${scanTime(email.last_scan)}`);
  if (email?.config?.last_check && email.config.last_check !== "-") {
    parts.push(`Mail through ${scanTime(email.config.last_check)}`);
  }
  if (email?.last_match?.identifier) {
    parts.push(
      `Last match ${email.last_match.identifier}${email.last_match.vrn ? ` / ${email.last_match.vrn}` : ""}`,
    );
  }
  if (email?.pending_retry_count) parts.push(`${email.pending_retry_count} retrying`);
  if (email?.last_error) parts.push(email.last_error);

  const hourly = status?.history_stats?.automation_hourly || [];
  const graph = hourly.slice(-Number(chartHours));
  const graphMax = Math.max(1, ...graph.map((entry) => entry.count));
  const graphTotal = graph.reduce((sum, entry) => sum + entry.count, 0);
  const labels = config.variable_labels || {};
  const mappings = config.label_mappings?.length
    ? config.label_mappings
    : DEFAULT_MAPPINGS.map((mapping) => ({
        ...mapping,
        label: labels[mapping.key] || mapping.label,
      }));
  const templates: EmailTemplate[] = config.templates?.length
    ? config.templates
    : [
        {
          name: config.subject_filter || "NCD CHECK",
          subject_filter: config.subject_filter || "NCD CHECK",
          label_mappings: mappings,
        },
      ];

  const updateTemplate = (index: number, next: EmailTemplate) => {
    const updated = templates.map((template, itemIndex) =>
      itemIndex === index ? next : template,
    );
    onConfigChange({
      ...config,
      templates: updated,
      subject_filter: updated[0]?.subject_filter || "NCD CHECK",
      label_mappings: updated[0]?.label_mappings || DEFAULT_MAPPINGS,
    });
  };

  const addTemplate = () => {
    onConfigChange({
      ...config,
      templates: [
        ...templates,
        {
          name: `Template ${templates.length + 1}`,
          subject_filter: "NCD CHECK",
          label_mappings: DEFAULT_MAPPINGS.map((mapping) => ({
            ...mapping,
          })),
        },
      ],
    });
  };

  const removeTemplate = (index: number) => {
    const updated = templates.filter(
      (_, itemIndex) => itemIndex !== index,
    );
    onConfigChange({
      ...config,
      templates: updated,
      subject_filter: updated[0]?.subject_filter || "NCD CHECK",
      label_mappings: updated[0]?.label_mappings || DEFAULT_MAPPINGS,
    });
  };

  const replyModules: ReplyModule[] = config.reply_modules?.length
    ? config.reply_modules
    : DEFAULT_REPLY_MODULES;
  const replyTemplates: ReplyTemplate[] = config.reply_templates?.length
    ? config.reply_templates
    : DEFAULT_REPLY_TEMPLATES;

  const updateReplyTemplate = (index: number, next: ReplyTemplate) => {
    const updated = replyTemplates.map((template, itemIndex) =>
      itemIndex === index ? next : template,
    );
    onConfigChange({
      ...config,
      reply_templates: updated,
      default_reply_template:
        config.default_reply_template || updated[0]?.id,
    });
  };

  const addReplyTemplate = () => {
    const id = `template-${Date.now()}`;
    onConfigChange({
      ...config,
      reply_templates: [
        ...replyTemplates,
        {
          id,
          name: `Template ${replyTemplates.length + 1}`,
          modules: [],
        },
      ],
      default_reply_template:
        config.default_reply_template || replyTemplates[0]?.id || id,
    });
  };

  const removeReplyTemplate = (index: number) => {
    const updated = replyTemplates.filter(
      (_, itemIndex) => itemIndex !== index,
    );
    const defaultId = updated.some(
      (item) => item.id === config.default_reply_template,
    )
      ? config.default_reply_template
      : updated[0]?.id;
    onConfigChange({
      ...config,
      reply_templates: updated,
      default_reply_template: defaultId,
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Automation</h1>
        <p className="text-sm text-muted-foreground">
          Controls, mailing and Outlook email matching.
        </p>
      </div>

      <Tabs value={tab} onValueChange={onTabChange}>
        <TabsList>
          <TabsTrigger value="controls">Controls</TabsTrigger>
          <TabsTrigger value="sender">Mailing</TabsTrigger>
          <TabsTrigger value="review">Review</TabsTrigger>
          <TabsTrigger value="filter">Filters</TabsTrigger>
          <TabsTrigger value="template">Templates</TabsTrigger>
        </TabsList>

        <TabsContent value="controls" className="mt-4">
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Automation</CardTitle>
                <CardDescription>Outlook NCD email monitor</CardDescription>
                <CardAction>
                  <StatusBadge tone={state.tone}>{state.text}</StatusBadge>
                </CardAction>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                {loginRequired ? (
                  <Alert>
                    <KeyRoundIcon />
                    <AlertTitle>Sign-in needed</AlertTitle>
                    <AlertDescription>
                      Sign in to keep checking NCD emails.
                    </AlertDescription>
                    <div className="col-start-2 mt-2">
                      <Button size="sm" onClick={onStartLogin}>
                        Sign in
                      </Button>
                    </div>
                  </Alert>
                ) : null}

                <p className="text-sm leading-relaxed text-muted-foreground">
                  {parts.join(" · ") ||
                    "Not started yet. Start the monitor when you're ready."}
                </p>

                <ButtonGroup>
                  <Button
                    size="sm"
                    variant={email?.running ? "outline" : "default"}
                    onClick={onToggleMonitor}
                    disabled={email?.status === "stopping"}
                  >
                    {email?.running ? <PauseIcon /> : <PlayIcon />}
                    {email?.running
                      ? email.status === "stopping"
                        ? "Stopping..."
                        : "Pause"
                      : "Start"}
                  </Button>
                  <Button size="sm" variant="outline" onClick={onScanNow}>
                    <ScanLineIcon />
                    Scan now
                  </Button>
                  <Button
                    size="icon-sm"
                    variant="outline"
                    onClick={onSyncOutlook}
                    aria-label="Sync Outlook"
                  >
                    <RefreshCwIcon />
                  </Button>
                </ButtonGroup>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Automation checks</CardTitle>
                <CardDescription>
                  {graphTotal} completed in the last {chartHours} hours.
                </CardDescription>
                <CardAction>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    size="sm"
                    value={chartHours}
                    onValueChange={(value) => value && setChartHours(value)}
                  >
                    <ToggleGroupItem value="12">12h</ToggleGroupItem>
                    <ToggleGroupItem value="24">24h</ToggleGroupItem>
                  </ToggleGroup>
                </CardAction>
              </CardHeader>
              <CardContent>
                <div className="flex h-36 items-end gap-1">
                  {graph.map((entry, index) => (
                    <div
                      key={`${entry.hour}-${index}`}
                      tabIndex={0}
                      role="img"
                      className="flex-1 cursor-default rounded-t bg-primary/70 outline-none transition-colors hover:bg-primary focus-visible:bg-primary"
                      style={{
                        height: `${Math.max(4, (entry.count / graphMax) * 100)}%`,
                      }}
                      aria-label={`${entry.hour}: ${entry.count} checks`}
                      onMouseEnter={() => setHoveredHour(index)}
                      onMouseLeave={() => setHoveredHour(null)}
                      onFocus={() => setHoveredHour(index)}
                      onBlur={() => setHoveredHour(null)}
                    />
                  ))}
                </div>
                <div className="mt-2 flex items-center justify-between gap-2 text-[10px] text-muted-foreground">
                  <span>{graph[0]?.hour || ""}</span>
                  <span className="text-xs font-medium text-foreground">
                    {hoveredHour !== null && graph[hoveredHour]
                      ? `${graph[hoveredHour].hour} · ${graph[hoveredHour].count} check${graph[hoveredHour].count === 1 ? "" : "s"}`
                      : "Hover a bar"}
                  </span>
                  <span>Now</span>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Email history</CardTitle>
              <CardDescription>
                Checks from Outlook in the last 12 hours.
              </CardDescription>
              <CardAction>
                <Badge variant="outline">{emailHistory.length}</Badge>
              </CardAction>
            </CardHeader>
            <CardContent>
              {emailHistory.length ? (
                <div className="overflow-x-auto rounded-md border">
                  <Table className="min-w-[760px] table-fixed">
                    <colgroup>
                      <col className="w-40" />
                      <col className="w-36" />
                      <col className="w-24" />
                      <col />
                      <col className="w-36" />
                    </colgroup>
                    <TableHeader>
                      <TableRow className="bg-muted/50 hover:bg-muted/50">
                        <TableHead>Date</TableHead>
                        <TableHead>Identifier</TableHead>
                        <TableHead>Type</TableHead>
                        <TableHead>Subject</TableHead>
                        <TableHead>Status</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {emailHistory.map((item) => (
                        <TableRow
                          key={item.id}
                          className="cursor-pointer"
                          onClick={() => onOpenCase(item.id)}
                        >
                          <TableCell className="whitespace-nowrap text-muted-foreground">
                            {formatTime(
                              item.finished_at || item.started_at,
                            )}
                          </TableCell>
                          <TableCell className="font-medium">
                            {item.nric || "–"}
                          </TableCell>
                          <TableCell>
                            {item.identifier_type ||
                              (item.search_type === "vehicle"
                                ? "VRN"
                                : "Person")}
                          </TableCell>
                          <TableCell className="truncate text-muted-foreground">
                            {item.email_subject || "–"}
                          </TableCell>
                          <TableCell>
                            <StatusBadge tone={statusTone(item)}>
                              {statusLabel(item)}
                            </StatusBadge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  No email checks in the last 12 hours.
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Activity</CardTitle>
              <CardAction>
                <Badge variant="outline">
                  {email?.running
                    ? email?.status === "error"
                      ? "Retrying"
                      : "Live"
                    : "Paused"}
                </Badge>
              </CardAction>
            </CardHeader>
            <CardContent>
              {events.length ? (
                <ScrollArea type="always" className="h-56">
                  <div className="flex flex-col divide-y pr-3">
                    {events.map((event, index) => (
                      <div
                        key={`${event.time}-${index}`}
                        className="flex gap-3 py-2 text-xs leading-relaxed first:pt-0"
                      >
                        <span className="w-14 shrink-0 tabular-nums text-muted-foreground">
                          {event.time || "–"}
                        </span>
                        <span className="min-w-0">{event.message}</span>
                      </div>
                    ))}
                  </div>
                </ScrollArea>
              ) : (
                <p className="text-sm text-muted-foreground">No activity yet.</p>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="sender" className="mt-4">
          <SenderView
            replies={replies}
            templates={replyTemplates}
            onSend={onSendReply}
            onDismiss={onDismissReply}
            onOpenCase={onOpenCase}
            onSelectTemplate={onRenderReplyTemplate}
            onEditBody={onEditReplyBody}
            onSaveBody={onSaveReplyBody}
          />
        </TabsContent>

        <TabsContent value="review" className="mt-4">
          <ReviewView
            items={reviewItems}
            filter={reviewFilter}
            onFilterChange={onReviewFilterChange}
            onOpenCase={onOpenCase}
            onComplete={onComplete}
            onDismiss={onDismiss}
            onNavigate={(view) => onNavigate(view as View)}
          />
        </TabsContent>

        <TabsContent value="filter" className="mt-4">
          <div className="flex flex-col gap-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h1 className="text-2xl font-semibold tracking-tight">
                  Filters
                </h1>
                <p className="text-sm text-muted-foreground">
                  {templates.length} filters
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={addTemplate}>
                <PlusIcon />
                Add filter
              </Button>
            </div>

            <div className="flex flex-col gap-4">
              {templates.map((template, index) => (
                <FilterTemplateCard
                  key={index}
                  template={template}
                  index={index}
                  canDelete={templates.length > 1}
                  onChange={(next) => updateTemplate(index, next)}
                  onDelete={() => removeTemplate(index)}
                />
              ))}
            </div>
          </div>
        </TabsContent>

        <TabsContent value="template" className="mt-4">
          <div className="flex flex-col gap-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h1 className="text-2xl font-semibold tracking-tight">
                  Templates
                </h1>
                <p className="text-sm text-muted-foreground">
                  {replyTemplates.length} template
                  {replyTemplates.length === 1 ? "" : "s"}
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={addReplyTemplate}
              >
                <PlusIcon />
                Add template
              </Button>
            </div>

            <div className="flex flex-col gap-4">
              {replyTemplates.map((template, index) => (
                <ReplyTemplateCard
                  key={template.id || index}
                  template={template}
                  index={index}
                  modules={replyModules}
                  canDelete={replyTemplates.length > 1}
                  onChange={(next) => updateReplyTemplate(index, next)}
                  onDelete={() => removeReplyTemplate(index)}
                />
              ))}
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
