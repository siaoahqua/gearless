import { useState } from "react";
import {
  ChevronsUpDownIcon,
  CopyIcon,
  ExternalLinkIcon,
  MailIcon,
  SearchIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { CloseButton } from "@/components/ui/close-button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Card,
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
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Item,
  ItemContent,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { Spinner } from "@/components/ui/spinner";
import { PageHeader } from "@/components/page-header";
import { ReasonRow } from "@/components/reason-row";
import {
  AccidentReportCards,
  ClaimCards,
  PolicyCards,
} from "@/components/detail-cards";
import { VehicleTable } from "@/components/vehicle-table";
import type { ResultData } from "@/lib/types";

export function SearchView({
  identifier,
  onIdentifierChange,
  busy,
  result,
  onSearch,
  onOpenInGears,
  onCopyResult,
  onSendEmail,
  onCloseSearch,
}: {
  identifier: string;
  onIdentifierChange: (value: string) => void;
  busy: boolean;
  result: { data: ResultData; identifier: string } | null;
  onSearch: () => void;
  onOpenInGears: (data: ResultData) => Promise<void>;
  onCopyResult: () => void;
  onSendEmail: (data: ResultData) => void;
  onCloseSearch: () => void;
}) {
  const [opening, setOpening] = useState(false);
  const summary = result?.data?.summary;
  const title = summary?.title || result?.identifier || "Result";

  const open = async () => {
    if (!result) return;
    setOpening(true);
    try {
      await onOpenInGears(result.data);
    } finally {
      setOpening(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Search"
        description="Run a new NRIC, FIN, UEN, work pass or vehicle check."
      />

      <Card>
        <CardHeader>
          <CardTitle>New check</CardTitle>
          <CardDescription>
            Enter an identifier to check NCD and vehicle records in GEARS.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <form
            onSubmit={(event) => {
              event.preventDefault();
              onSearch();
            }}
          >
            <Field orientation="horizontal">
              <Input
                type="search"
                value={identifier}
                onChange={(event) => onIdentifierChange(event.target.value)}
                autoComplete="off"
                spellCheck={false}
                placeholder="e.g. S1234567D or SBA1234G"
                aria-label="Identifier"
                autoFocus
              />
              <Button type="submit" disabled={busy}>
                {busy ? <Spinner /> : null}
                Search
              </Button>
            </Field>
          </form>

          {busy ? (
            <Item variant="muted" size="sm">
              <ItemMedia>
                <Spinner />
              </ItemMedia>
              <ItemContent>
                <ItemTitle>Searching GEARS...</ItemTitle>
              </ItemContent>
            </Item>
          ) : null}
        </CardContent>
      </Card>

      {result ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex flex-col gap-1">
              <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
              <p className="text-sm text-muted-foreground">
                Latest check result
              </p>
            </div>
            <div className="flex items-center gap-2">
              <ButtonGroup>
                <Button
                  size="sm"
                  onClick={open}
                  disabled={opening || !result.data.billableActionID}
                >
                  {opening ? <Spinner /> : <ExternalLinkIcon />}
                  Open in GEARS
                </Button>
                <Button size="sm" variant="outline" onClick={onCopyResult}>
                  <CopyIcon />
                  Copy
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onSendEmail(result.data)}
                >
                  <MailIcon />
                  Send email
                </Button>
              </ButtonGroup>
              <CloseButton
                onClick={onCloseSearch}
                aria-label="Close search"
              />
            </div>
          </div>

          {result.data.issues?.length ? (
            <Card size="sm">
              <CardHeader>
                <CardTitle>What needs attention</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="flex flex-col gap-2">
                  {result.data.issues.map((reason, index) => (
                    <ReasonRow key={index} reason={reason} />
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}

          {summary?.fields?.length ? (
            <Card>
              <CardHeader>
                <CardTitle>Summary</CardTitle>
                <CardDescription>{title}</CardDescription>
              </CardHeader>
              <CardContent>
                <dl className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                  {summary.fields.map((field, index) => (
                    <div key={index} className="flex flex-col gap-1">
                      <dt className="text-xs font-medium text-muted-foreground">
                        {field.label}
                      </dt>
                      <dd className="text-sm">{field.value || "–"}</dd>
                    </div>
                  ))}
                </dl>
              </CardContent>
            </Card>
          ) : null}

          {(summary?.vehicle_groups || []).map((group, index) => (
            <div key={index} className="flex flex-col gap-3">
              <h3 className="text-sm font-medium">
                {group.type || "Vehicles"}
              </h3>
              <VehicleTable vehicles={group.vehicles || []} />
            </div>
          ))}

          <ClaimCards claims={summary?.claims} />
          <AccidentReportCards claims={summary?.claims} />
          <PolicyCards policies={summary?.policies} />

          <Collapsible>
            <CollapsibleTrigger
              render={
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full justify-between px-0"
                />
              }
            >
              Technical details
              <ChevronsUpDownIcon />
            </CollapsibleTrigger>
            <CollapsibleContent>
              <pre className="mt-2 max-h-72 overflow-auto rounded-md border bg-muted/50 p-3 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-muted-foreground">
                {JSON.stringify(result.data, null, 2)}
              </pre>
            </CollapsibleContent>
          </Collapsible>
        </div>
      ) : !busy ? (
        <Card>
          <Empty className="border-0">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <SearchIcon />
              </EmptyMedia>
              <EmptyTitle>No check yet</EmptyTitle>
              <EmptyDescription>
                Enter an identifier above to run a new NCD check.
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        </Card>
      ) : null}
    </div>
  );
}
