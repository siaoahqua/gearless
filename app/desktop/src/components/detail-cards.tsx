import type { ReactNode } from "react";
import { ChevronDownIcon } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Badge } from "@/components/ui/badge";
import type {
  AccidentDetail,
  ClaimDetail,
  PolicyDetail,
} from "@/lib/types";

function DetailRow({
  label,
  value,
  wide = false,
}: {
  label: string;
  value?: string;
  wide?: boolean;
}) {
  return (
    <div className={`flex flex-col gap-0.5 ${wide ? "sm:col-span-2 lg:col-span-3" : ""}`}>
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="text-sm break-words whitespace-pre-wrap">
        {value && value !== "-" ? value : "–"}
      </dd>
    </div>
  );
}

function parseClaimDate(value?: string) {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(value || ""));
  if (!match) return null;
  const [, day, month, year] = match;
  return new Date(Number(year), Number(month) - 1, Number(day));
}

function claimGroups(claims: ClaimDetail[], recentOnly = false) {
  const now = new Date();
  const threeYearsAgo = new Date(now);
  threeYearsAgo.setFullYear(now.getFullYear() - 3);
  const fiveYearsAgo = new Date(now);
  fiveYearsAgo.setFullYear(now.getFullYear() - 5);

  const recent: ClaimDetail[] = [];
  const older: ClaimDetail[] = [];
  for (const claim of claims) {
    const date = parseClaimDate(claim.date);
    if (!date) continue;
    if (date >= threeYearsAgo) recent.push(claim);
    else if (!recentOnly && date >= fiveYearsAgo) older.push(claim);
  }
  return { recent, older };
}

function matchedReportsText(claim: ClaimDetail) {
  const list = (claim.matched_reports || [])
    .map((item) =>
      item.reference
        ? `${item.reference}${item.vehicle && item.vehicle !== "-" ? ` (${item.vehicle})` : ""}`
        : "",
    )
    .filter(Boolean);
  return list.join(", ");
}

function ClaimCard({ claim }: { claim: ClaimDetail }) {
  const claimType = claim.claim_type || claim.category || "-";
  const title = "Claim";
  return (
    <Collapsible>
      <Card className="w-full min-w-0 gap-0 overflow-hidden py-0">
        <CollapsibleTrigger
          render={
            <button
              type="button"
              className="group flex w-full min-w-0 items-center justify-between gap-4 px-5 py-3 text-left"
            />
          }
        >
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">{title}</span>
                {claim.reference ? (
                  <Badge variant="outline">{claim.reference}</Badge>
                ) : null}
                {claim.claim_type && claim.claim_type !== "-" ? (
                  <Badge variant="secondary">{claimType}</Badge>
                ) : null}
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {[
                  claim.date,
                  claim.status,
                  claim.insurer,
                  claim.policy,
                  claim.vehicle,
                ]
                  .filter((item) => item && item !== "-")
                  .join(" · ") || "View details"}
              </div>
            </div>
            <ChevronDownIcon className="size-4 shrink-0 text-muted-foreground transition-transform duration-200 group-data-panel-open:rotate-180" />
          </CollapsibleTrigger>
        <CollapsibleContent>
          <CardContent className="border-t pt-4 pb-5">
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <DetailRow label="Claim number" value={claim.reference} />
              <DetailRow label="Claim year" value={claim.claim_year} />
              <DetailRow label="Claim type" value={claimType} />
              <DetailRow label="Claim Status" value={claim.status} />
              <DetailRow label="Incurred amount" value={claim.amount} />
              <DetailRow label="Date of Accident" value={claim.date} />
              <DetailRow label="Liability code" value={claim.liability_code} />
              <DetailRow
                label="Liability percent"
                value={claim.liability_percent}
              />
              <DetailRow label="Policy" value={claim.policy} />
              <DetailRow label="Insurer" value={claim.insurer} />
              <DetailRow
                label="Last Process Date"
                value={claim.submission_date}
              />
              {claim.party && claim.party !== "-" ? (
                <DetailRow label="Party" value={claim.party} />
              ) : null}
              <DetailRow
                label="Claim Description"
                value={claim.circumstances}
                wide
              />
            </dl>
          </CardContent>
        </CollapsibleContent>
      </Card>
    </Collapsible>
  );
}

function AccidentReportCard({ report }: { report: ClaimDetail }) {
  return (
    <Collapsible>
      <Card className="w-full min-w-0 gap-0 overflow-hidden py-0">
        <CollapsibleTrigger
          render={
            <button
              type="button"
              className="group flex w-full min-w-0 items-center justify-between gap-4 px-5 py-3 text-left"
            />
          }
        >
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">Accident Report</span>
                {report.reference ? (
                  <Badge variant="outline">{report.reference}</Badge>
                ) : null}
                {report.driver_ic && report.driver_ic !== "-" ? (
                  <Badge variant="secondary">{report.driver_ic}</Badge>
                ) : null}
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {[
                  report.date,
                  report.status,
                  report.insurer,
                  report.policy,
                  report.vehicle,
                ]
                  .filter((item) => item && item !== "-")
                  .join(" · ") || "View details"}
              </div>
            </div>
            <ChevronDownIcon className="size-4 shrink-0 text-muted-foreground transition-transform duration-200 group-data-panel-open:rotate-180" />
          </CollapsibleTrigger>
        <CollapsibleContent>
          <CardContent className="border-t pt-4 pb-5">
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <DetailRow label="Accident Report" value={report.reference} />
              <DetailRow label="Date of Accident" value={report.date} />
              <DetailRow label="Claim Status" value={report.status} />
              <DetailRow label="Owner name" value={report.owner_name} />
              <DetailRow label="Driver name" value={report.driver_name} />
              <DetailRow label="Driver IC" value={report.driver_ic} />
              <DetailRow
                label="Vehicle Manufacturer"
                value={report.make}
              />
              <DetailRow label="Late report" value={report.late_report} />
              <DetailRow
                label="Any Injured Persons"
                value={report.any_injured}
              />
              <DetailRow
                label="Any 3rd Party Involved"
                value={report.any_other_vehicle_damage}
              />
              <DetailRow label="Insurer" value={report.insurer} />
              <DetailRow label="Policy" value={report.policy} />
              <DetailRow label="Vehicle" value={report.vehicle} />
              <DetailRow
                label="Matched Reports"
                value={matchedReportsText(report)}
              />
              <DetailRow label="Purchased by" value={report.purchased_by} />
              <DetailRow
                label="Detailed circumstances"
                value={report.circumstances}
                wide
              />
            </dl>
          </CardContent>
        </CollapsibleContent>
      </Card>
    </Collapsible>
  );
}

function GroupedCards({
  items,
  title,
  renderCard,
}: {
  items: ClaimDetail[];
  title: string;
  renderCard: (item: ClaimDetail, index: number) => ReactNode;
}) {
  if (!items.length) return null;
  const { recent, older } = claimGroups(items);
  if (!recent.length && !older.length) return null;
  return (
    <div className="flex w-full min-w-0 flex-col gap-4">
      <h3 className="text-sm font-medium">
        {title} ({recent.length + older.length})
      </h3>
      {recent.length ? (
        <div className="flex flex-col gap-3">
          <h4 className="text-xs font-medium text-muted-foreground">
            Last 3 years
          </h4>
          {recent.map((item, index) => (
            <div key={index}>{renderCard(item, index)}</div>
          ))}
        </div>
      ) : null}
      {older.length ? (
        <div className="flex flex-col gap-3">
          <h4 className="text-xs font-medium text-muted-foreground">
            Last 5 years
          </h4>
          {older.map((item, index) => (
            <div key={index}>{renderCard(item, index)}</div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function ClaimCards({ claims }: { claims?: ClaimDetail[] }) {
  const list = (claims || []).filter(
    (claim) => claim.record_type !== "accident_report",
  );
  if (!list.length) return null;
  return (
    <GroupedCards
      items={list}
      title="Claims"
      renderCard={(claim) => <ClaimCard claim={claim} />}
    />
  );
}

export function AccidentReportCards({ claims }: { claims?: ClaimDetail[] }) {
  const list = (claims || []).filter(
    (claim) => claim.record_type === "accident_report",
  );
  if (!list.length) return null;
  return (
    <GroupedCards
      items={list}
      title="Accident reports"
      renderCard={(report) => <AccidentReportCard report={report} />}
    />
  );
}

function PolicyCard({ policy }: { policy: PolicyDetail }) {
  return (
    <Collapsible>
      <Card className="w-full min-w-0 gap-0 overflow-hidden py-0">
        <CollapsibleTrigger
          render={
            <button
              type="button"
              className="group flex w-full min-w-0 items-center justify-between gap-4 px-5 py-3 text-left"
            />
          }
        >
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">Policy</span>
                {policy.reference ? (
                  <Badge variant="outline">{policy.reference}</Badge>
                ) : null}
                {policy.vehicle && policy.vehicle !== "-" ? (
                  <Badge variant="secondary">{policy.vehicle}</Badge>
                ) : null}
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {[
                  policy.effective,
                  policy.insurer,
                  policy.reference,
                  policy.vehicle,
                  policy.nric,
                ]
                  .filter((item) => item && item !== "-")
                  .join(" · ") || "View details"}
              </div>
            </div>
            <ChevronDownIcon className="size-4 shrink-0 text-muted-foreground transition-transform duration-200 group-data-panel-open:rotate-180" />
          </CollapsibleTrigger>
        <CollapsibleContent>
          <CardContent className="border-t pt-4 pb-5">
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <DetailRow label="Name" value={policy.name} />
              <DetailRow label="Vehicle No" value={policy.vehicle} />
              <DetailRow label="Policy" value={policy.reference} />
              <DetailRow label="NRIC/Co Reg No" value={policy.nric} />
              <DetailRow label="Period From" value={policy.effective} />
              <DetailRow label="Period To" value={policy.expiration} />
              <DetailRow
                label="Policy Cancellation Date"
                value={policy.cancellation_date}
              />
              <DetailRow
                label="Last process date"
                value={policy.last_process}
              />
              <DetailRow label="Current NCD" value={policy.current_ncd} />
              <DetailRow label="Renewal NCD" value={policy.renewal_ncd} />
              <DetailRow label="NCD Protection" value={policy.protection} />
              <DetailRow label="Insurer" value={policy.insurer} />
              <DetailRow label="Is fleet" value={policy.policy_type} />
              <DetailRow
                label="Policy remark"
                value={policy.remark}
                wide
              />
            </dl>
          </CardContent>
        </CollapsibleContent>
      </Card>
    </Collapsible>
  );
}

export function PolicyCards({ policies }: { policies?: PolicyDetail[] }) {
  if (!policies?.length) return null;
  return (
    <div className="flex w-full min-w-0 flex-col gap-3">
      <h3 className="text-sm font-medium">
        Policies ({policies.length})
      </h3>
      {policies.map((policy, index) => (
        <PolicyCard
          key={`${policy.reference}-${index}`}
          policy={policy}
        />
      ))}
    </div>
  );
}

export function AccidentCards({
  accidents,
}: {
  accidents?: AccidentDetail[];
}) {
  if (!accidents?.length) return null;
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">
        Accident statistics ({accidents.length})
      </h3>
      {accidents.map((accident, index) => (
        <Card key={`${accident.period}-${index}`} className="px-5 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium">
              {accident.period || "Accident report"}
            </span>
            <span className="text-sm text-muted-foreground">
              Total: {accident.total || "0"}
            </span>
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            {accident.start} – {accident.end}
          </div>
        </Card>
      ))}
    </div>
  );
}
