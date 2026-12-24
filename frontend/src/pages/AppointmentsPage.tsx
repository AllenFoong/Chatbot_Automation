// 预约总览（D86）：像 GPiS 的 Appointment System 那样一行一个预约的表格，只用来看。
// - 资料 = GPiS 的预约（后端只读）+ 本系统待确认的请求（黄色底，Waiting for clinic）。
// - 换日期才重新读后端；搜寻、医生、状态、排序都在网页上做，打字马上有结果，名字也不会出现在网址里。
// - 每分钟自动更新（浏览器分页没在看的时候不更新）。

import { useEffect, useMemo, useState } from "react";
import { ArrowDownIcon, ArrowUpIcon, SearchIcon } from "lucide-react";
import { Link } from "react-router";
import * as api from "../api";
import { Badge, Empty, ErrorBox, Field, Loading, Notice, Page, PageHeader, Tabs } from "../components";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { NativeSelect } from "../components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { addDays, clinicToday, formatDate, formatDateTime } from "../format";
import { useLoad } from "../hooks";
import { ChevronLeftIcon, ChevronRightIcon, RefreshIcon } from "../icons";
import { cn } from "../lib/utils";
import type { AppointmentRow } from "../types";

const REFRESH_MS = 60_000;
/** 三个月可以有几千行：先画这么多，按 Show all 才画全部 */
const FIRST_ROWS = 500;

const ALL = "ALL";
/** 待确认的请求的状态：和 GPiS 的状态分开，GPiS 有一样的字也不会混在一起 */
const WAITING = "REQUEST";

type SortKey = "date" | "patient_name" | "doctor_name" | "status";
interface Sort {
  key: SortKey;
  desc: boolean;
}

const statusOf = (r: AppointmentRow) => (r.kind === "REQUEST" ? WAITING : r.status || "No status");
const statusLabel = (status: string) => (status === WAITING ? "Waiting for clinic" : status);
const digitsOf = (s: string) => s.replace(/\D/g, "");

/** 名字、Remarks、号码有没有搜寻的字。号码不管 -、空格、0 或 +60 开头 */
export function matches(row: AppointmentRow, search: string): boolean {
  const q = search.trim().toLowerCase();
  if (!q) return true;
  if (`${row.patient_name}\n${row.remarks}\n${row.phone}`.toLowerCase().includes(q)) return true;
  if (!/^[\d\s+-]+$/.test(q)) return false;
  const digits = digitsOf(q).replace(/^(60|0)/, "");
  return digits.length >= 3 && digitsOf(row.phone).includes(digits);
}

/** 排序；一样的话照日期、时间（后端已经排好，sort 不会打乱一样的） */
export function sortRows(rows: AppointmentRow[], { key, desc }: Sort): AppointmentRow[] {
  const value = (r: AppointmentRow) =>
    key === "date" ? `${r.date} ${r.time ?? ""}` : key === "status" ? statusLabel(statusOf(r)) : r[key];
  return [...rows].sort((a, b) => value(a).localeCompare(value(b)) * (desc ? -1 : 1));
}

/** 状态的分页：全部、待确认的请求，再来 GPiS 有的状态（多的排前面）；数目 = 其他筛选之后有几个 */
function statusTabs(all: AppointmentRow[], filtered: AppointmentRow[]) {
  const count = (rows: AppointmentRow[], status: string) => rows.filter((r) => statusOf(r) === status).length;
  const gpis = [...new Set(all.filter((r) => r.kind === "GPIS").map(statusOf))].sort(
    (a, b) => count(all, b) - count(all, a) || a.localeCompare(b),
  );
  return [
    { value: ALL, label: "All", count: filtered.length },
    ...[...gpis, WAITING].map((s) => ({ value: s, label: statusLabel(s), count: count(filtered, s) })),
  ];
}

function SortHead({ label, sortKey, sort, onSort }: {
  label: string;
  sortKey: SortKey;
  sort: Sort;
  onSort: (sort: Sort) => void;
}) {
  const active = sort.key === sortKey;
  return (
    <TableHead
      className={headCell}
      aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}
    >
      <button
        type="button"
        className="inline-flex cursor-pointer items-center gap-1 rounded-sm uppercase outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/30"
        onClick={() => onSort({ key: sortKey, desc: active && !sort.desc })}
      >
        {label}
        {active && (sort.desc ? <ArrowDownIcon className="size-3.5" aria-hidden="true" /> : <ArrowUpIcon className="size-3.5" aria-hidden="true" />)}
      </button>
    </TableHead>
  );
}

// 表头固定在上面（表格自己上下拉）；格线像 Excel
const headCell = "sticky top-0 z-10 border-r bg-muted shadow-[inset_0_-1px_0_var(--border)] last:border-r-0";
const cell = "border-r py-2 last:border-r-0";

function Row({ row }: { row: AppointmentRow }) {
  const waiting = row.kind === "REQUEST";
  const cancelled = /^(cancell?ed|postponed?)$/i.test(row.status);
  return (
    <TableRow className={cn(waiting && "bg-warning-bg hover:bg-warning-bg", cancelled && !waiting && "text-muted-foreground")}>
      <TableCell className={cn(cell, "whitespace-nowrap tabular-nums")}>{formatDate(row.date)}</TableCell>
      <TableCell className={cn(cell, "font-medium whitespace-nowrap tabular-nums")}>{row.time}</TableCell>
      <TableCell className={cn(cell, "min-w-44 font-medium")}>{row.patient_name}</TableCell>
      <TableCell className={cn(cell, "whitespace-nowrap")}>{row.doctor_name}</TableCell>
      <TableCell className={cn(cell, "whitespace-nowrap")}>
        {waiting ? (
          <Link to="/requests" title="Open Requests" className="rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/30">
            <Badge kind="pending">{statusLabel(WAITING)}</Badge>
          </Link>
        ) : (
          row.status && <Badge kind={cancelled ? "cancelled" : row.status}>{row.status}</Badge>
        )}
      </TableCell>
      <TableCell className={cn(cell, "min-w-52")}>{row.remarks}</TableCell>
      <TableCell className={cn(cell, "whitespace-nowrap tabular-nums")}>{row.phone}</TableCell>
    </TableRow>
  );
}

export default function AppointmentsPage() {
  const [range, setRange] = useState(() => {
    const today = clinicToday();
    return { from: today, to: today };
  });
  const [search, setSearch] = useState("");
  const [doctor, setDoctor] = useState("");
  const [status, setStatus] = useState(ALL);
  const [sort, setSort] = useState<Sort>({ key: "date", desc: false });
  const [showAll, setShowAll] = useState(false);
  const { data, error, loading, reload } = useLoad(
    () => api.appointments.list(range.from, range.to),
    [range.from, range.to],
    REFRESH_MS,
  );
  useEffect(() => setShowAll(false), [range.from, range.to]);

  const today = clinicToday();
  const rows = useMemo(() => data?.rows ?? [], [data]);
  const doctors = useMemo(
    () => [...new Map(rows.filter((r) => r.doctor_id).map((r) => [r.doctor_id, r.doctor_name]))].sort(),
    [rows],
  );
  // 换了日期，那几天没有这位医生 / 这个状态：选单里还是要看得到选了什么
  if (doctor && !doctors.some(([id]) => id === doctor)) doctors.push([doctor, doctor]);
  const filtered = useMemo(
    () => rows.filter((r) => (!doctor || r.doctor_id === doctor) && matches(r, search)),
    [rows, doctor, search],
  );
  const tabs = useMemo(() => statusTabs(rows, filtered), [rows, filtered]);
  if (!tabs.some((t) => t.value === status)) tabs.push({ value: status, label: statusLabel(status), count: 0 });
  const shown = useMemo(
    () => sortRows(status === ALL ? filtered : filtered.filter((r) => statusOf(r) === status), sort),
    [filtered, status, sort],
  );
  const visible = showAll ? shown : shown.slice(0, FIRST_ROWS);
  const isFiltered = search.trim() !== "" || doctor !== "" || status !== ALL;

  const setFrom = (from: string) => from && setRange((r) => ({ from, to: r.to < from ? from : r.to }));
  const setTo = (to: string) => to && setRange((r) => ({ from: r.from > to ? to : r.from, to }));
  const move = (days: number) => setRange((r) => ({ from: addDays(r.from, days), to: addDays(r.to, days) }));
  const isRange = (from: string, to: string) => range.from === from && range.to === to;
  const quick = [
    { label: "Today", from: today, to: today },
    { label: "Tomorrow", from: addDays(today, 1), to: addDays(today, 1) },
    { label: "Next 7 days", from: today, to: addDays(today, 6) },
    { label: "Next 30 days", from: today, to: addDays(today, 29) },
  ];

  function clearFilters() {
    setSearch("");
    setDoctor("");
    setStatus(ALL);
  }

  return (
    <Page className="max-w-[1600px]">
      <PageHeader
        title="Appointments"
        description="GPiS appointments, plus requests from WhatsApp that are still waiting for the clinic. View only: add and change appointments in GPiS."
        actions={
          <>
            {data && (
              <span className="self-center text-xs text-muted-foreground">
                {data.source} · read {formatDateTime(data.read_at)}
              </span>
            )}
            <Button type="button" variant="outline" disabled={loading} onClick={reload}>
              <RefreshIcon />
              Refresh
            </Button>
          </>
        }
      />

      <div className="flex flex-col gap-4 rounded-xl border bg-card p-4 shadow-xs">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-wrap items-end gap-1.5">
            <Button type="button" variant="outline" size="icon" aria-label="Previous day" title="Previous day" onClick={() => move(-1)}>
              <ChevronLeftIcon />
            </Button>
            <Field label="From">
              <Input type="date" value={range.from} onChange={(e) => setFrom(e.target.value)} />
            </Field>
            <Field label="To">
              <Input type="date" value={range.to} onChange={(e) => setTo(e.target.value)} />
            </Field>
            <Button type="button" variant="outline" size="icon" aria-label="Next day" title="Next day" onClick={() => move(1)}>
              <ChevronRightIcon />
            </Button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {quick.map((q) => (
              <Button
                key={q.label}
                type="button"
                variant={isRange(q.from, q.to) ? "secondary" : "ghost"}
                aria-pressed={isRange(q.from, q.to)}
                onClick={() => setRange({ from: q.from, to: q.to })}
              >
                {q.label}
              </Button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Search" className="min-w-60 flex-1">
            <span className="relative block">
              <SearchIcon className="pointer-events-none absolute top-2.5 left-3 size-4 text-muted-foreground" aria-hidden="true" />
              <Input
                type="search"
                className="pl-9"
                placeholder="Patient name, phone or remarks"
                autoComplete="off"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </span>
          </Field>
          <Field label="Doctor" className="w-44">
            <NativeSelect value={doctor} onChange={(e) => setDoctor(e.target.value)}>
              <option value="">All doctors</option>
              {doctors.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </NativeSelect>
          </Field>
          {isFiltered && (
            <Button type="button" variant="ghost" onClick={clearFilters}>
              Clear filters
            </Button>
          )}
        </div>
      </div>

      <ErrorBox message={error} onRetry={reload} />
      {data && data.undated_requests > 0 && (
        <Notice tone="warning">
          {data.undated_requests} waiting request(s) have no date yet, so they are not in this table. See{" "}
          <Link to="/requests" className="underline underline-offset-2">
            Requests
          </Link>
          .
        </Notice>
      )}

      {!data ? (
        loading && <Loading />
      ) : (
        <>
          <Tabs label="Status" value={status} options={tabs} onChange={setStatus} />
          {shown.length === 0 ? (
            <Empty>{isFiltered ? "No appointments match these filters." : "No appointments on these dates."}</Empty>
          ) : (
            <div className="overflow-hidden rounded-xl border bg-card shadow-xs [&_[data-slot=table-container]]:max-h-[max(360px,calc(100vh-240px))] [&_[data-slot=table-container]]:overflow-auto">
              <Table aria-label="Appointments">
                <TableHeader>
                  <TableRow>
                    <SortHead label="Date" sortKey="date" sort={sort} onSort={setSort} />
                    <TableHead className={headCell}>Time</TableHead>
                    <SortHead label="Patient" sortKey="patient_name" sort={sort} onSort={setSort} />
                    <SortHead label="Doctor" sortKey="doctor_name" sort={sort} onSort={setSort} />
                    <SortHead label="Status" sortKey="status" sort={sort} onSort={setSort} />
                    <TableHead className={headCell}>Remarks</TableHead>
                    <TableHead className={headCell}>Phone</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {visible.map((r) => (
                    <Row key={r.key} row={r} />
                  ))}
                </TableBody>
              </Table>
              <div className="flex flex-wrap items-center gap-x-3 border-t bg-muted px-3 py-2 text-xs text-muted-foreground">
                <span>
                  {visible.length < shown.length
                    ? `First ${visible.length} of ${shown.length} rows`
                    : `${shown.length} ${shown.length === 1 ? "row" : "rows"}`}
                  {shown.length < rows.length && ` (${rows.length} before filters)`}
                </span>
                {visible.length < shown.length && (
                  <Button type="button" variant="link" size="sm" onClick={() => setShowAll(true)}>
                    Show all
                  </Button>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </Page>
  );
}
