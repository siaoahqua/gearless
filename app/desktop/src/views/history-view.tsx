import { useMemo, useState } from "react";
import {
  type Column,
  type ColumnDef,
  type FilterFn,
  type RowSelectionState,
  type SortingState,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import {
  ArrowDownIcon,
  ArrowUpIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ChevronsUpDownIcon,
  ClockIcon,
  MoreHorizontalIcon,
  SearchIcon,
  SlidersHorizontalIcon,
  Trash2Icon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmailSheet } from "@/components/email-sheet";
import { StatusBadge } from "@/components/status-badge";
import {
  emailHistoryDateValue,
  emailHistoryIdentifiers,
  emailHistorySearchText,
  emailHistoryTime,
} from "@/lib/email-history";
import { classifyIdentifier } from "@/lib/identifier";
import {
  formatTime,
  sourceLabel,
  statusLabel,
  statusTone,
} from "@/lib/format";
import type {
  CheckedEmail,
  EmailHistoryItem,
  HistoryItem,
  SentEmail,
} from "@/lib/types";

function IdentifierTags({ values }: { values: string[] }) {
  if (!values.length) {
    return <span className="text-muted-foreground">–</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {values.map((identifier) => (
        <Badge
          key={identifier}
          variant="secondary"
          className="max-w-full truncate font-normal"
        >
          {identifier}
        </Badge>
      ))}
    </div>
  );
}

function ColumnHeader<TData>({
  column,
  title,
}: {
  column: Column<TData, unknown>;
  title: string;
}) {
  if (!column.getCanSort()) {
    return <span>{title}</span>;
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="-ml-3 h-8 data-[state=open]:bg-accent"
        >
          {title}
          {column.getIsSorted() === "desc" ? (
            <ArrowDownIcon />
          ) : column.getIsSorted() === "asc" ? (
            <ArrowUpIcon />
          ) : (
            <ChevronsUpDownIcon />
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start">
        <DropdownMenuItem onClick={() => column.toggleSorting(false)}>
          <ArrowUpIcon />
          Ascending
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => column.toggleSorting(true)}>
          <ArrowDownIcon />
          Descending
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const globalFilterFn: FilterFn<HistoryItem> = (row, _columnId, value) => {
  const haystack = [
    row.original.nric,
    row.original.email_subject,
    row.original.review_reason,
    row.original.identifier_type,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return haystack.includes(String(value).toLowerCase());
};

export function HistoryView({
  items,
  checkedEmails,
  sentEmails,
  tab,
  onTabChange,
  filter,
  source,
  query,
  emailQuery,
  onFilterChange,
  onSourceChange,
  onQueryChange,
  onEmailQueryChange,
  onOpenCase,
  onDelete,
  onDeleteMany,
  onDeleteEmails,
  onNavigate,
  onRecheckEmail,
  onReplyEmail,
}: {
  items: HistoryItem[];
  checkedEmails: CheckedEmail[];
  sentEmails: SentEmail[];
  tab: "checks" | "emails";
  onTabChange: (value: "checks" | "emails") => void;
  filter: string;
  source: string;
  query: string;
  emailQuery: string;
  onFilterChange: (value: string) => void;
  onSourceChange: (value: string) => void;
  onQueryChange: (value: string) => void;
  onEmailQueryChange: (value: string) => void;
  onOpenCase: (id: number) => void;
  onDelete: (id: number) => void;
  onDeleteMany: (ids: number[]) => void;
  onDeleteEmails: (emails: EmailHistoryItem[]) => void;
  onNavigate: (view: "search") => void;
  onRecheckEmail: (id: number) => void;
  onReplyEmail: (email: CheckedEmail) => void;
}) {
  const [selectedEmailKey, setSelectedEmailKey] = useState<string | null>(null);
  const [emailTypeFilter, setEmailTypeFilter] = useState("all");
  const [sorting, setSorting] = useState<SortingState>([
    { id: "date", desc: true },
  ]);
  const [emailSorting, setEmailSorting] = useState<SortingState>([
    { id: "date", desc: true },
  ]);
  const [pagination, setPagination] = useState({ pageIndex: 0, pageSize: 10 });
  const [rowSelection, setRowSelection] = useState<RowSelectionState>({});
  const [emailPagination, setEmailPagination] = useState({
    pageIndex: 0,
    pageSize: 10,
  });
  const [emailRowSelection, setEmailRowSelection] =
    useState<RowSelectionState>({});

  const emailHistory = useMemo<EmailHistoryItem[]>(() => {
    const checked: EmailHistoryItem[] = checkedEmails.map((email) => ({
      ...email,
      kind: "checked",
      history_id: `checked-${email.id}`,
    }));
    const sent: EmailHistoryItem[] = sentEmails.map((email) => ({
      ...email,
      kind: "sent",
      history_id: `sent-${email.id}`,
    }));
    return [...checked, ...sent].sort((left, right) => {
      const difference = emailHistoryTime(right) - emailHistoryTime(left);
      if (difference !== 0) return difference;
      return right.history_id.localeCompare(left.history_id);
    });
  }, [checkedEmails, sentEmails]);

  const filteredEmailHistory = useMemo(() => {
    const needle = emailQuery.trim().toLowerCase();
    return emailHistory.filter((email) => {
      if (emailTypeFilter === "incoming" && email.kind !== "checked") {
        return false;
      }
      if (emailTypeFilter === "outgoing" && email.kind !== "sent") {
        return false;
      }
      if (needle && !emailHistorySearchText(email).includes(needle)) {
        return false;
      }
      return true;
    });
  }, [emailHistory, emailTypeFilter, emailQuery]);

  const activeEmailFilters = emailTypeFilter !== "all" ? 1 : 0;
  const selectedEmail =
    emailHistory.find((email) => email.history_id === selectedEmailKey) ||
    null;

  const emailColumns = useMemo<ColumnDef<EmailHistoryItem>[]>(
    () => [
      {
        id: "select",
        header: ({ table }) => {
          const rows = table.getRowModel().rows;
          const selectedCount = rows.filter((row) => row.getIsSelected()).length;
          return (
            <Checkbox
              checked={
                selectedCount === 0
                  ? false
                  : selectedCount === rows.length
                    ? true
                    : "indeterminate"
              }
              onCheckedChange={(value) =>
                table.toggleAllPageRowsSelected(Boolean(value))
              }
              aria-label="Select all emails"
            />
          );
        },
        cell: ({ row }) => (
          <Checkbox
            checked={row.getIsSelected()}
            onCheckedChange={(value) => row.toggleSelected(Boolean(value))}
            onClick={(event) => event.stopPropagation()}
            aria-label="Select email"
          />
        ),
        enableSorting: false,
        enableHiding: false,
      },
      {
        id: "date",
        accessorFn: (row) => emailHistoryTime(row),
        header: ({ column }) => <ColumnHeader column={column} title="Date" />,
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-muted-foreground">
            {formatTime(emailHistoryDateValue(row.original))}
          </span>
        ),
      },
      {
        id: "subject",
        accessorFn: (row) => String(row.subject || "").toLowerCase(),
        header: ({ column }) => (
          <ColumnHeader column={column} title="Subject" />
        ),
        cell: ({ row }) => (
          <span className="block truncate font-medium">
            {row.original.subject || "No subject"}
          </span>
        ),
      },
      {
        id: "identifier",
        accessorFn: (row) =>
          emailHistoryIdentifiers(row).join(" ").toLowerCase(),
        header: ({ column }) => (
          <ColumnHeader column={column} title="Identifier" />
        ),
        cell: ({ row }) => (
          <IdentifierTags values={emailHistoryIdentifiers(row.original)} />
        ),
      },
      {
        id: "address",
        accessorFn: (row) =>
          String(
            row.kind === "sent"
              ? row.to_address || ""
              : row.sender || "",
          ).toLowerCase(),
        header: ({ column }) => (
          <ColumnHeader column={column} title="From / To" />
        ),
        cell: ({ row }) => (
          <span className="block truncate">
            {row.original.kind === "sent"
              ? row.original.to_address || "–"
              : row.original.sender || "–"}
          </span>
        ),
      },
      {
        id: "types",
        accessorFn: (row) => (row.kind === "sent" ? "Outgoing" : "Incoming"),
        header: ({ column }) => (
          <ColumnHeader column={column} title="Types" />
        ),
        cell: ({ row }) => (
          <StatusBadge tone={row.original.kind === "sent" ? "ok" : "neutral"}>
            {row.original.kind === "sent" ? "Outgoing" : "Incoming"}
          </StatusBadge>
        ),
      },
      {
        id: "actions",
        header: () => null,
        enableSorting: false,
        enableHiding: false,
        cell: ({ row }) => (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={(event) => event.stopPropagation()}
                aria-label="Email actions"
              >
                <MoreHorizontalIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                onClick={(event) => {
                  event.stopPropagation();
                  setSelectedEmailKey(row.original.history_id);
                }}
              >
                Open
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                variant="destructive"
                onClick={(event) => {
                  event.stopPropagation();
                  onDeleteEmails([row.original]);
                }}
              >
                <Trash2Icon />
                Delete
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        ),
      },
    ],
    [onDeleteEmails],
  );

  const emailTable = useReactTable({
    data: filteredEmailHistory,
    columns: emailColumns,
    state: {
      sorting: emailSorting,
      rowSelection: emailRowSelection,
      pagination: emailPagination,
    },
    onSortingChange: setEmailSorting,
    onRowSelectionChange: setEmailRowSelection,
    onPaginationChange: setEmailPagination,
    enableRowSelection: true,
    getRowId: (row) => row.history_id,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
  });

  const emailRowCount = emailTable.getFilteredRowModel().rows.length;
  const emailPageCount = Math.max(emailTable.getPageCount(), 1);
  const selectedEmailItems = filteredEmailHistory.filter((email) =>
    Boolean(emailRowSelection[email.history_id]),
  );

  const columns = useMemo<ColumnDef<HistoryItem>[]>(
    () => [
      {
        id: "select",
        header: ({ table }) => (
          <Checkbox
            checked={
              table.getIsAllPageRowsSelected() ||
              (table.getIsSomePageRowsSelected() ? "indeterminate" : false)
            }
            onCheckedChange={(value) =>
              table.toggleAllPageRowsSelected(Boolean(value))
            }
            aria-label="Select all"
          />
        ),
        cell: ({ row }) => (
          <Checkbox
            checked={row.getIsSelected()}
            onCheckedChange={(value) => row.toggleSelected(Boolean(value))}
            onClick={(event) => event.stopPropagation()}
            aria-label="Select check"
          />
        ),
        enableSorting: false,
        enableHiding: false,
      },
      {
        id: "date",
        accessorFn: (row) =>
          new Date(row.finished_at || row.started_at || 0).getTime(),
        header: ({ column }) => <ColumnHeader column={column} title="Date" />,
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-muted-foreground">
            {formatTime(row.original.finished_at || row.original.started_at)}
          </span>
        ),
      },
      {
        accessorKey: "nric",
        header: ({ column }) => (
          <ColumnHeader column={column} title="Identifier" />
        ),
        cell: ({ row }) => (
          <span className="font-medium">{row.original.nric || "–"}</span>
        ),
      },
      {
        id: "type",
        accessorFn: (row) =>
          row.identifier_type ||
          classifyIdentifier(row.nric || "").identifierType ||
          (row.search_type === "vehicle" ? "VRN" : "Person"),
        header: ({ column }) => <ColumnHeader column={column} title="Type" />,
      },
      {
        id: "source",
        accessorFn: (row) => sourceLabel(row.source),
        header: ({ column }) => <ColumnHeader column={column} title="Source" />,
        cell: ({ row }) => <span>{sourceLabel(row.original.source)}</span>,
      },
      {
        id: "status",
        accessorFn: (row) => statusLabel(row),
        header: ({ column }) => <ColumnHeader column={column} title="Status" />,
        cell: ({ row }) => (
          <StatusBadge tone={statusTone(row.original)}>
            {statusLabel(row.original)}
          </StatusBadge>
        ),
      },
      {
        id: "actions",
        header: () => null,
        enableSorting: false,
        enableHiding: false,
        cell: ({ row }) => (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={(event) => event.stopPropagation()}
                aria-label="Check actions"
              >
                <MoreHorizontalIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                onClick={(event) => {
                  event.stopPropagation();
                  onOpenCase(row.original.id);
                }}
              >
                Open
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                variant="destructive"
                onClick={(event) => {
                  event.stopPropagation();
                  onDelete(row.original.id);
                }}
              >
                <Trash2Icon />
                Delete
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        ),
      },
    ],
    [onDelete, onOpenCase],
  );

  const tabData = useMemo(
    () =>
      items.filter((item) => {
        if (source === "email" && item.source !== "email") return false;
        if (source === "manual" && item.source === "email") return false;
        if (filter === "review") return Boolean(item.needs_review);
        if (filter === "ok") return !item.needs_review;
        return true;
      }),
    [items, filter, source],
  );

  const table = useReactTable({
    data: tabData,
    columns,
    state: { sorting, globalFilter: query, pagination, rowSelection },
    onSortingChange: setSorting,
    onGlobalFilterChange: (updater) => {
      const value = typeof updater === "function" ? updater(query) : updater;
      onQueryChange(String(value ?? ""));
    },
    onPaginationChange: setPagination,
    onRowSelectionChange: setRowSelection,
    enableRowSelection: true,
    getRowId: (row) => String(row.id),
    globalFilterFn,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
  });

  const rowCount = table.getFilteredRowModel().rows.length;
  const pageCount = Math.max(table.getPageCount(), 1);
  const selectedIds = table
    .getSelectedRowModel()
    .rows.map((row) => row.original.id);
  const activeFilters =
    (source !== "all" ? 1 : 0) + (filter !== "all" ? 1 : 0);

  return (
    <div className="flex flex-col gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">History</h1>
        <p className="text-sm text-muted-foreground">
          Every check and email stored on this PC.
        </p>
      </div>

      <Tabs
        value={tab}
        onValueChange={(value) =>
          onTabChange(value === "emails" ? "emails" : "checks")
        }
      >
        <TabsList>
          <TabsTrigger value="checks">Checks</TabsTrigger>
          <TabsTrigger value="emails">Emails</TabsTrigger>
        </TabsList>
      </Tabs>

      {tab === "emails" ? (
        <Card>
          <CardHeader>
            <CardTitle>All emails</CardTitle>
            <CardDescription>
              {emailHistory.length
                ? `${emailHistory.length} email${emailHistory.length === 1 ? "" : "s"}`
                : "No emails yet"}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <InputGroup className="max-w-xs">
                <InputGroupAddon>
                  <SearchIcon />
                </InputGroupAddon>
                <InputGroupInput
                  value={emailQuery}
                  onChange={(event) => {
                    onEmailQueryChange(event.target.value);
                    setEmailPagination((current) => ({
                      ...current,
                      pageIndex: 0,
                    }));
                  }}
                  placeholder="Search emails history"
                  autoComplete="off"
                />
              </InputGroup>
              <div className="flex flex-wrap items-center gap-2">
                {selectedEmailItems.length ? (
                  <Button
                    variant="destructive"
                    size="sm"
                    onClick={() => onDeleteEmails(selectedEmailItems)}
                  >
                    <Trash2Icon />
                    Delete selected ({selectedEmailItems.length})
                  </Button>
                ) : null}
                <Popover>
                  <span className="relative">
                    <PopoverTrigger asChild>
                      <Button
                        variant={activeEmailFilters ? "secondary" : "outline"}
                        size="icon-sm"
                        aria-label="Filters"
                        aria-pressed={activeEmailFilters > 0}
                      >
                        <SlidersHorizontalIcon />
                      </Button>
                    </PopoverTrigger>
                    {activeEmailFilters ? (
                      <span className="pointer-events-none absolute -top-0.5 -right-0.5 size-2 rounded-full bg-primary" />
                    ) : null}
                  </span>
                  <PopoverContent align="end" className="w-72 space-y-4">
                    <div className="space-y-2">
                      <p className="text-xs font-medium text-muted-foreground">
                        Types
                      </p>
                      <Tabs
                        value={emailTypeFilter}
                        onValueChange={(value) => {
                          setEmailTypeFilter(value);
                          setEmailPagination((current) => ({
                            ...current,
                            pageIndex: 0,
                          }));
                        }}
                      >
                        <TabsList className="grid w-full grid-cols-3">
                          <TabsTrigger value="all">All</TabsTrigger>
                          <TabsTrigger value="incoming">Incoming</TabsTrigger>
                          <TabsTrigger value="outgoing">Outgoing</TabsTrigger>
                        </TabsList>
                      </Tabs>
                    </div>
                    {activeEmailFilters ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="w-full"
                        onClick={() => setEmailTypeFilter("all")}
                      >
                        Clear filters
                      </Button>
                    ) : null}
                  </PopoverContent>
                </Popover>
              </div>
            </div>

            {emailHistory.length === 0 ? (
              <Empty className="border">
                <EmptyHeader>
                  <EmptyMedia variant="icon">
                    <ClockIcon />
                  </EmptyMedia>
                  <EmptyTitle>No emails yet</EmptyTitle>
                  <EmptyDescription>
                    Emails checked or sent by gearless appear here.
                  </EmptyDescription>
                </EmptyHeader>
              </Empty>
            ) : filteredEmailHistory.length === 0 ? (
              <Empty className="border">
                <EmptyHeader>
                  <EmptyMedia variant="icon">
                    <ClockIcon />
                  </EmptyMedia>
                  <EmptyTitle>No emails match</EmptyTitle>
                  <EmptyDescription>
                    Try a different filter or search.
                  </EmptyDescription>
                </EmptyHeader>
              </Empty>
            ) : (
              <>
              <div className="overflow-x-auto rounded-md border">
                <Table className="min-w-[820px] table-fixed">
                  <colgroup>
                    <col className="w-12" />
                    <col className="w-40" />
                    <col className="w-44" />
                    <col className="w-28" />
                    <col className="w-28" />
                    <col className="w-40" />
                    <col className="w-12" />
                  </colgroup>
                  <TableHeader>
                    {emailTable.getHeaderGroups().map((headerGroup) => (
                      <TableRow
                        key={headerGroup.id}
                        className="bg-muted/50 hover:bg-muted/50"
                      >
                        {headerGroup.headers.map((header) => (
                          <TableHead key={header.id}>
                            {header.isPlaceholder
                              ? null
                              : flexRender(
                                  header.column.columnDef.header,
                                  header.getContext(),
                                )}
                          </TableHead>
                        ))}
                      </TableRow>
                    ))}
                  </TableHeader>
                  <TableBody>
                    {emailTable.getRowModel().rows.map((row) => (
                      <TableRow
                        key={row.id}
                        className="cursor-pointer"
                        onClick={() =>
                          setSelectedEmailKey(row.original.history_id)
                        }
                      >
                        {row.getVisibleCells().map((cell) => (
                          <TableCell key={cell.id}>
                            {flexRender(
                              cell.column.columnDef.cell,
                              cell.getContext(),
                            )}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-muted-foreground">
                  {emailRowCount} email{emailRowCount === 1 ? "" : "s"}
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-sm text-muted-foreground">
                    Rows per page
                  </span>
                  <Select
                    value={String(
                      emailTable.getState().pagination.pageSize,
                    )}
                    onValueChange={(value) =>
                      emailTable.setPageSize(Number(value))
                    }
                  >
                    <SelectTrigger className="h-8 w-[70px]">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent side="top">
                      {[10, 20, 30, 50].map((size) => (
                        <SelectItem key={size} value={String(size)}>
                          {size}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <div className="whitespace-nowrap text-sm text-muted-foreground">
                    Page{" "}
                    {emailTable.getState().pagination.pageIndex + 1} of{" "}
                    {emailPageCount}
                  </div>
                  <Button
                    variant="outline"
                    size="icon-sm"
                    onClick={() => emailTable.previousPage()}
                    disabled={!emailTable.getCanPreviousPage()}
                    aria-label="Previous page"
                  >
                    <ChevronLeftIcon />
                  </Button>
                  <Button
                    variant="outline"
                    size="icon-sm"
                    onClick={() => emailTable.nextPage()}
                    disabled={!emailTable.getCanNextPage()}
                    aria-label="Next page"
                  >
                    <ChevronRightIcon />
                  </Button>
                </div>
              </div>
            </>
            )}
          </CardContent>
        </Card>
      ) : (
      <Card>
        <CardHeader>
          <CardTitle>All checks</CardTitle>
          <CardDescription>
            {items.length
              ? `${items.length} check${items.length === 1 ? "" : "s"}`
              : "No stored checks yet"}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <InputGroup className="max-w-xs">
              <InputGroupAddon>
                <SearchIcon />
              </InputGroupAddon>
              <InputGroupInput
                value={query}
                onChange={(event) => {
                  onQueryChange(event.target.value);
                  setPagination((current) => ({ ...current, pageIndex: 0 }));
                }}
                placeholder="Search check history"
                autoComplete="off"
              />
            </InputGroup>
            <div className="flex flex-wrap items-center gap-2">
              {selectedIds.length ? (
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => onDeleteMany(selectedIds)}
                >
                  <Trash2Icon />
                  Delete selected ({selectedIds.length})
                </Button>
              ) : null}
              <Popover>
                <span className="relative">
                  <PopoverTrigger asChild>
                    <Button
                      variant={activeFilters ? "secondary" : "outline"}
                      size="icon-sm"
                      aria-label="Filters"
                      aria-pressed={activeFilters > 0}
                    >
                      <SlidersHorizontalIcon />
                    </Button>
                  </PopoverTrigger>
                  {activeFilters ? (
                    <span className="pointer-events-none absolute -top-0.5 -right-0.5 size-2 rounded-full bg-primary" />
                  ) : null}
                </span>
                <PopoverContent align="end" className="w-72 space-y-4">
                  <div className="space-y-2">
                    <p className="text-xs font-medium text-muted-foreground">
                      Source
                    </p>
                    <Tabs
                      value={source}
                      onValueChange={(value) => {
                        onSourceChange(value);
                        setPagination((current) => ({
                          ...current,
                          pageIndex: 0,
                        }));
                      }}
                    >
                      <TabsList className="grid w-full grid-cols-3">
                        <TabsTrigger value="all">All</TabsTrigger>
                        <TabsTrigger value="email">Email</TabsTrigger>
                        <TabsTrigger value="manual">Manual</TabsTrigger>
                      </TabsList>
                    </Tabs>
                  </div>
                  <div className="space-y-2">
                    <p className="text-xs font-medium text-muted-foreground">
                      Status
                    </p>
                    <Tabs
                      value={filter}
                      onValueChange={(value) => {
                        onFilterChange(value);
                        setPagination((current) => ({
                          ...current,
                          pageIndex: 0,
                        }));
                      }}
                    >
                      <TabsList className="grid w-full grid-cols-3">
                        <TabsTrigger value="all">All</TabsTrigger>
                        <TabsTrigger value="review">Review</TabsTrigger>
                        <TabsTrigger value="ok">Completed</TabsTrigger>
                      </TabsList>
                    </Tabs>
                  </div>
                  {activeFilters ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="w-full"
                      onClick={() => {
                        onSourceChange("all");
                        onFilterChange("all");
                        setPagination((current) => ({
                          ...current,
                          pageIndex: 0,
                        }));
                      }}
                    >
                      Clear filters
                    </Button>
                  ) : null}
                </PopoverContent>
              </Popover>
            </div>
          </div>

          {rowCount === 0 ? (
            <Empty className="border">
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <ClockIcon />
                </EmptyMedia>
                <EmptyTitle>
                  {items.length > 0 ? "No checks match" : "No checks yet"}
                </EmptyTitle>
                <EmptyDescription>
                  {items.length > 0
                    ? "Try a different filter or search."
                    : "Checks appear here automatically."}
                </EmptyDescription>
              </EmptyHeader>
              {items.length === 0 ? (
                <EmptyContent>
                  <Button onClick={() => onNavigate("search")}>
                    Check something
                  </Button>
                </EmptyContent>
              ) : null}
            </Empty>
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table className="min-w-[820px] table-fixed">
                  <colgroup>
                    <col className="w-12" />
                    <col className="w-40" />
                    <col className="w-44" />
                    <col className="w-28" />
                    <col className="w-28" />
                    <col className="w-40" />
                    <col className="w-12" />
                  </colgroup>
                  <TableHeader>
                    {table.getHeaderGroups().map((headerGroup) => (
                      <TableRow
                        key={headerGroup.id}
                        className="bg-muted/50 hover:bg-muted/50"
                      >
                        {headerGroup.headers.map((header) => (
                          <TableHead key={header.id}>
                            {header.isPlaceholder
                              ? null
                              : flexRender(
                                  header.column.columnDef.header,
                                  header.getContext(),
                                )}
                          </TableHead>
                        ))}
                      </TableRow>
                    ))}
                  </TableHeader>
                  <TableBody>
                    {table.getRowModel().rows.map((row) => (
                      <TableRow
                        key={row.id}
                        className="cursor-pointer"
                        onClick={() => onOpenCase(row.original.id)}
                      >
                        {row.getVisibleCells().map((cell) => (
                          <TableCell key={cell.id}>
                            {flexRender(
                              cell.column.columnDef.cell,
                              cell.getContext(),
                            )}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-muted-foreground">
                  {rowCount} check{rowCount === 1 ? "" : "s"}
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-sm text-muted-foreground">
                    Rows per page
                  </span>
                  <Select
                    value={String(table.getState().pagination.pageSize)}
                    onValueChange={(value) => table.setPageSize(Number(value))}
                  >
                    <SelectTrigger className="h-8 w-[70px]">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent side="top">
                      {[10, 20, 30, 50].map((size) => (
                        <SelectItem key={size} value={String(size)}>
                          {size}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <div className="whitespace-nowrap text-sm text-muted-foreground">
                    Page {table.getState().pagination.pageIndex + 1} of {pageCount}
                  </div>
                  <Button
                    variant="outline"
                    size="icon-sm"
                    onClick={() => table.previousPage()}
                    disabled={!table.getCanPreviousPage()}
                    aria-label="Previous page"
                  >
                    <ChevronLeftIcon />
                  </Button>
                  <Button
                    variant="outline"
                    size="icon-sm"
                    onClick={() => table.nextPage()}
                    disabled={!table.getCanNextPage()}
                    aria-label="Next page"
                  >
                    <ChevronRightIcon />
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
      )}
      <EmailSheet
        open={Boolean(selectedEmail)}
        onOpenChange={(open) => {
          if (!open) setSelectedEmailKey(null);
        }}
        email={selectedEmail}
        onCheckAgain={onRecheckEmail}
        onReply={(email) => {
          setSelectedEmailKey(null);
          onReplyEmail(email);
        }}
      />
    </div>
  );
}
