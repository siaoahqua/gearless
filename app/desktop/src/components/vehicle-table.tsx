import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import type { Vehicle } from "@/lib/types";

export function VehicleTable({ vehicles }: { vehicles: Vehicle[] }) {
  return (
    <div className="overflow-x-auto rounded-md border">
      <Table className="w-full table-fixed">
        <colgroup>
          <col className="w-[16%]" />
          <col className="w-[32%]" />
          <col className="w-[16%]" />
          <col className="w-[16%]" />
          <col className="w-[20%]" />
        </colgroup>
        <TableHeader>
          <TableRow className="bg-muted/50 hover:bg-muted/50">
            <TableHead className="h-9 text-xs">VRN</TableHead>
            <TableHead className="h-9 text-xs">Insurer</TableHead>
            <TableHead className="h-9 text-xs">Current NCD</TableHead>
            <TableHead className="h-9 text-xs">Renewal NCD</TableHead>
            <TableHead className="h-9 text-xs">Protection</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {vehicles.length === 0 ? (
            <TableRow>
              <TableCell colSpan={5} className="h-14 text-center text-sm text-muted-foreground">
                No vehicles returned.
              </TableCell>
            </TableRow>
          ) : (
            vehicles.map((vehicle, index) => (
              <TableRow
                key={`${vehicle.vrn || "vehicle"}-${index}`}
                className={cn(vehicle.attention && "bg-muted/60 font-medium")}
              >
                <TableCell className="align-top font-medium break-words whitespace-normal">
                  {vehicle.vrn || "–"}
                </TableCell>
                <TableCell className="align-top break-words whitespace-normal">
                  {vehicle.insurer || "–"}
                </TableCell>
                <TableCell className="align-top whitespace-nowrap">
                  {vehicle.currentNcd || "–"}
                </TableCell>
                <TableCell className="align-top whitespace-nowrap">
                  {vehicle.renewalNcd || "–"}
                </TableCell>
                <TableCell className="align-top break-words whitespace-normal">
                  {vehicle.protection || "–"}
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
