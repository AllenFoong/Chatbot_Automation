// 预约总览（D86，外观 D88）：像 GPiS 的 Appointment System 那样一行一个预约的表格，只用来看。
// - 资料 = GPiS 的预约（后端只读）+ 本系统待确认的请求（黄色底，Waiting for clinic）。
// - 上面的图：波浪图，每位医生一层；看一天时按一个时间只看那个时间，看几天时按一天去那一天。
// - 换日期才重新读后端；搜寻、医生、状态、时间、排序都在网页上做，打字马上有结果，名字也不会出现在网址里。
// - 每分钟自动更新（浏览器分页没在看的时候不更新）；新来的行会亮一下。

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { ArrowUpIcon, SearchIcon } from "lucide-react";
import { Link } from "react-router";
import * as api from "../api";
import { Badge, Empty, ErrorBox, Loading, Notice, Page, usePageTitle } from "../components";
import { Button } from "../components/ui/button";
import Counter from "../components/vendor/Counter";
import Scanner from "../components/vendor/Scanner";
import SpotlightCard from "../components/vendor/SpotlightCard";
import { Input } from "../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { addDays, clinicToday, formatDate, formatDateTime } from "../format";
import { useLoad } from "../hooks";
import { ChevronLeftIcon, ChevronRightIcon, RefreshIcon } from "../icons";
import { cn } from "../lib/utils";
import type { AppointmentRow } from "../types";
import "./appointments.css";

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

const isCancelled = (r: AppointmentRow) => r.kind === "GPIS" && /^(cancell?ed|postponed?)$/i.test(r.status);
/** 图上算一位病人：取消的、00:00 的提醒、OFF DAY 记录不算（和空档的规则一样）；待确认的请求另外一个颜色 */
export const isPatient = (r: AppointmentRow) =>
  !isCancelled(r) && /^\d\d:\d\d$/.test(r.time ?? "") && r.time !== "00:00" && !/OFF\s*DAY/i.test(r.remarks);

/** 医生的颜色、等诊所处理的颜色：在 index.css 的 :root */
const DOCTOR_COLORS = ["var(--doc-1)", "var(--doc-2)", "var(--doc-3)", "var(--doc-4)"] as const;
const WAITING_COLOR = "var(--waiting)";

/** 1 → 0：背景动 8 秒，再用 2 秒慢慢停下（柜台电脑整天开着这一页，不能一直重画） */
function useSettling(): number {
  const [pace, setPace] = useState(1);
  useEffect(() => {
    const began = performance.now();
    const timer = setInterval(() => {
      const next = Math.min(1, Math.max(0, (10_000 - (performance.now() - began)) / 2000));
      setPace(next);
      if (next === 0) clearInterval(timer);
    }, 200);
    return () => clearInterval(timer);
  }, []);
  return pace;
}

/** 蓝色的线，扫描光从上扫到下；标题后面的线淡一点，字才看得清楚；按一下会荡开一圈。没有 WebGL 的电脑只看到底色 */
function ScannerBackdrop() {
  const pace = useSettling();
  return (
    <Scanner
      className="!absolute inset-0"
      lightMode
      color1="#9dbdff"
      color2="#2f5bea"
      color3="#0fb5dd"
      speed={0.5 * pace}
      sweepSpeed={0.3 * pace}
      bandDensity={11}
      vignette={0}
      grain={false}
      scanline={false}
      opacity={0.75}
      style={{ maskImage: "linear-gradient(to bottom, rgb(0 0 0 / 0.3) 0, rgb(0 0 0 / 0.3) 72px, #000 130px)" }}
    />
  );
}

/** 标题区 */
function Hero({ children }: { children: ReactNode }) {
  return (
    <header className="appt-hero relative overflow-hidden rounded-2xl border">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <ScannerBackdrop />
      </div>
      <div className="relative">{children}</div>
    </header>
  );
}

/** 玻璃卡片：鼠标经过时有光跟着走 */
function GlassCard({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <SpotlightCard
      theme="light"
      spotlightColor="var(--glow)"
      spotlightSize={280}
      proximity={0}
      intensity={0.24}
      className={cn("appt-glass !rounded-xl !p-4", className)}
      style={{ "--spotlight-card-surface": "var(--glass)", "--spotlight-card-border": "var(--glass-edge)" } as CSSProperties}
    >
      {children}
    </SpotlightCard>
  );
}

/** 一排按钮，选中的那块底色会滑过去 */
function Pills<T extends string>({ label, value, options, onChange, role, className, activeClass, itemClass }: {
  label: string;
  value: T | null;
  options: { value: T; label: string; count?: number; color?: string }[];
  onChange: (value: T) => void;
  role: "tablist" | "group";
  className: string;
  activeClass: string;
  itemClass: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [spot, setSpot] = useState<{ x: number; y: number; w: number; h: number } | null>(null);
  const signature = options.map((o) => `${o.value}${o.count}`).join();
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => {
      const on = el.querySelector<HTMLElement>("[data-on=true]");
      setSpot(on && { x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight });
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [value, signature]);
  return (
    <div ref={box} role={role} aria-label={label} className={cn("relative flex max-w-full overflow-x-auto rounded-full p-1", className)}>
      {spot && (
        <span
          aria-hidden="true"
          className={cn("absolute top-0 left-0 rounded-full transition-[transform,width] duration-300 ease-out", activeClass)}
          style={{ width: spot.w, height: spot.h, transform: `translate(${spot.x}px, ${spot.y}px)` }}
        />
      )}
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            data-on={on}
            {...(role === "tablist" ? { role: "tab", "aria-selected": on } : { "aria-pressed": on })}
            className={cn(
              "relative inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-full px-3 text-sm font-medium whitespace-nowrap transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40",
              itemClass,
            )}
            onClick={() => onChange(o.value)}
          >
            {o.color && <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: o.color }} />}
            {o.label}
            {o.count !== undefined && <> <span className="tabular-nums opacity-75">{o.count}</span></>}
          </button>
        );
      })}
    </div>
  );
}

interface Column {
  key: string;
  label: string; // 图下面的字；空的 = 不写
  name: string; // 读屏软件、滑过时显示
  patients: AppointmentRow[];
}

const minutesOf = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
const timeOf = (minutes: number) =>
  `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;

/** 一天：9:00–16:30 每半小时一格（有更早、更晚的就加长）；几天：一天一条 */
export function chartColumns(patients: AppointmentRow[], from: string, to: string): Column[] {
  const describe = (when: string, n: number) => `${when}, ${n} ${n === 1 ? "patient" : "patients"}`;
  if (from === to) {
    const halfHour = (r: AppointmentRow) => Math.floor(minutesOf(r.time!) / 30) * 30;
    const used = patients.map(halfHour);
    const first = Math.min(9 * 60, ...used);
    const last = Math.max(16 * 60 + 30, ...used);
    return Array.from({ length: (last - first) / 30 + 1 }, (_, i) => {
      const slot = first + i * 30;
      const here = patients.filter((r) => halfHour(r) === slot);
      return { key: timeOf(slot), label: slot % 60 ? "" : timeOf(slot), name: describe(timeOf(slot), here.length), patients: here };
    });
  }
  const days: string[] = [];
  for (let d = from; d <= to; d = addDays(d, 1)) days.push(d);
  const every = days.length > 45 ? 14 : days.length > 14 ? 7 : 1;
  return days.map((d, i) => {
    const here = patients.filter((r) => r.date === d);
    const [weekday, day, month] = formatDate(d).split(" ");
    return { key: d, label: i % every ? "" : every === 1 ? `${weekday} ${day}` : `${day} ${month}`, name: describe(formatDate(d), here.length), patients: here };
  });
}

/** 图上的哪一层：等诊所处理的请求、医生、没写医生的 */
const layerOf = (r: AppointmentRow) => (r.kind === "REQUEST" ? WAITING : r.doctor_id);

interface Layer {
  id: string;
  label: string;
  color: string;
}

interface Point {
  x: number;
  y: number;
}

/** 一段平滑的线：两头是平的，所以不会冲过真正的数目，数目一样的两层也会完全贴在一起 */
const bend = (a: Point, b: Point) => {
  const middle = (a.x + b.x) / 2;
  return `C${middle},${a.y} ${middle},${b.y} ${b.x},${b.y}`;
};
/** 只画 drawn 的几段；没给就全部 */
export function smoothPath(points: Point[], drawn: (segment: number) => boolean = () => true): string {
  let path = "";
  let joined = false;
  for (let i = 0; i < points.length - 1; i++) {
    const [a, b] = [points[i]!, points[i + 1]!];
    if (drawn(i)) path += `${joined ? "" : `M${a.x},${a.y}`}${bend(a, b)}`;
    joined = drawn(i);
  }
  return path;
}

/** 波浪图：每位医生一层，等诊所处理的在最上面；滑过看那个时间有几位，按一下只看那个时间 / 去那一天 */
function Chart({ columns, single, layers, layerOf, selected, now, onPick }: {
  columns: Column[];
  single: boolean;
  /** 由下往上 */
  layers: Layer[];
  layerOf: (r: AppointmentRow) => string;
  selected: string | null;
  /** 现在几点（分钟）；不是今天 = null */
  now: number | null;
  onPick: (key: string) => void;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const n = columns.length;
  const most = Math.max(single ? 4 : 1, ...columns.map((c) => c.patients.length));
  const nowAt = now === null || !single ? null : (now - minutesOf(columns[0]!.key)) / (n * 30);
  const center = (i: number) => ((i + 0.5) / n) * 100;
  const y = (count: number) => 99 - (count / most) * 82; // 上面留位置写数目
  const counts = columns.map((c) => layers.map((l) => c.patients.filter((r) => layerOf(r) === l.id).length));
  const upTo = (i: number, layer: number) => counts[i]!.slice(0, layer + 1).reduce((a, b) => a + b, 0);
  const edge = (layer: number) => {
    const inner = columns.map((_, i) => ({ x: center(i), y: y(layer < 0 ? 0 : upTo(i, layer)) }));
    return [{ x: 0, y: inner[0]!.y }, ...inner, { x: 100, y: inner[n - 1]!.y }];
  };
  const active = hover ?? (selected === null ? null : columns.findIndex((c) => c.key === selected));
  const shown = active === null || active < 0 ? null : active;
  const inside = shown === null ? [] : layers.map((l, k) => ({ ...l, count: counts[shown]![k]! })).filter((l) => l.count > 0);

  return (
    <div role="group" aria-label={single ? "Patients by time" : "Patients by day"} className="relative h-[132px] min-w-0 flex-1" onMouseLeave={() => setHover(null)}>
      <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 h-28">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="appt-wave absolute inset-0 size-full overflow-visible">
          <defs>
            {layers.map((l, k) => (
              <linearGradient key={l.id} id={`appt-fill-${k}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" style={{ stopColor: l.color, stopOpacity: 0.62 }} />
                <stop offset="1" style={{ stopColor: l.color, stopOpacity: 0.14 }} />
              </linearGradient>
            ))}
          </defs>
          {layers.map((l, k) => {
            const top = smoothPath(edge(k));
            const under = smoothPath(edge(k - 1).reverse());
            // 这一层有病人的地方才画线（edge 左右各多一点）
            const has = (i: number) => counts[Math.min(n - 1, Math.max(0, i - 1))]![k]! > 0;
            const line = smoothPath(edge(k), (i) => has(i) || has(i + 1));
            return line ? (
              <g key={l.id}>
                <path d={`${top}L${under.slice(1)}Z`} fill={`url(#appt-fill-${k})`} />
                <path d={line} fill="none" stroke={l.color} strokeWidth={2} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
              </g>
            ) : null;
          })}
          <line x1="0" x2="100" y1="99" y2="99" stroke="var(--border-strong)" vectorEffect="non-scaling-stroke" />
        </svg>
        {n <= 16 &&
          columns.map((c, i) =>
            c.patients.length > 0 ? (
              <span
                key={c.key}
                className={cn(
                  "appt-pop absolute -translate-x-1/2 -translate-y-full pb-1 text-xs font-semibold tabular-nums transition-opacity",
                  shown !== null && shown !== i && "opacity-40",
                )}
                style={{ left: `${center(i)}%`, top: `${y(c.patients.length)}%`, animationDelay: `${300 + i * 35}ms` }}
              >
                {c.patients.length}
              </span>
            ) : null,
          )}
        {nowAt !== null && nowAt >= 0 && nowAt <= 1 && (
          <span className={cn("absolute inset-y-0 w-px bg-foreground/70 transition-opacity", hover !== null && "opacity-30")} style={{ left: `${nowAt * 100}%` }}>
            <span className="absolute -top-1 left-0 rounded-sm bg-foreground px-1 text-[11px] leading-4 font-medium text-background">Now</span>
          </span>
        )}
        {shown !== null && (
          <>
            <span
              className="absolute inset-y-0 w-0 border-l border-dashed border-foreground/50 transition-[left] duration-200 ease-out"
              style={{ left: `${center(shown)}%` }}
            />
            {inside.map((l) => (
              <span
                key={l.id}
                className="absolute size-2.5 -translate-1/2 rounded-full border-2 border-card transition-[left,top] duration-200 ease-out"
                style={{ left: `${center(shown)}%`, top: `${y(upTo(shown, layers.findIndex((x) => x.id === l.id)))}%`, background: l.color }}
              />
            ))}
          </>
        )}
      </div>

      <div className="absolute inset-0 flex">
        {columns.map((c, i) => {
          const on = selected === c.key;
          return (
            <button
              key={c.key}
              type="button"
              aria-label={c.name}
              aria-pressed={single ? on : undefined}
              className={cn(
                "flex min-w-0 flex-1 cursor-pointer flex-col justify-end rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring/60",
                on && "bg-(--slot)",
              )}
              onMouseEnter={() => setHover(i)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              onClick={() => onPick(c.key)}
            >
              <span className={cn("flex h-5 justify-center pt-1 text-xs whitespace-nowrap text-(--hero-text-2) tabular-nums", n > 16 && !single && "justify-start")}>
                <span className={cn(single && i % 4 !== 0 && "max-sm:hidden", !single && n < 8 && i % 2 !== 0 && "max-sm:hidden")}>{c.label}</span>
              </span>
            </button>
          );
        })}
      </div>

      {shown !== null && (
        <div
          aria-hidden="true"
          className="appt-tip pointer-events-none absolute top-0 z-10 w-max rounded-lg border px-2.5 py-2 text-xs shadow-lg transition-[left,translate] duration-200 ease-out"
          style={{ left: `${center(shown)}%`, translate: shown < n / 2 ? "12px 0" : "calc(-100% - 12px) 0" }}
        >
          <p className="font-semibold">{columns[shown]!.name}</p>
          {inside.map((l) => (
            <p key={l.id} className="mt-0.5 flex items-center gap-1.5">
              <span className="size-2 rounded-full" style={{ background: l.color }} />
              {l.label} <span className="ml-auto pl-3 font-semibold tabular-nums">{l.count}</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

function SortHead({ label, sortKey, sort, onSort }: {
  label: string;
  sortKey: SortKey;
  sort: Sort;
  onSort: (sort: Sort) => void;
}) {
  const active = sort.key === sortKey;
  return (
    <TableHead className={headCell} aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}>
      <button
        type="button"
        className="inline-flex cursor-pointer items-center gap-1 rounded-sm outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/30"
        onClick={() => onSort({ key: sortKey, desc: active && !sort.desc })}
      >
        {label}
        {active && <ArrowUpIcon className={cn("size-3.5 transition-transform duration-300", sort.desc && "rotate-180")} aria-hidden="true" />}
      </button>
    </TableHead>
  );
}

// 表头固定在上面（表格自己上下拉），玻璃底：看得到下面的行滑过去；格线像 Excel
const headCell =
  "appt-glass-head sticky top-0 z-10 border-r text-sm normal-case tracking-normal shadow-[inset_0_-1px_0_var(--border)] last:border-r-0";
const cell = "border-r py-2 last:border-r-0";

/** 换日期、换筛选时，看得到的前几行一行接一行出现；后面的不动 */
const ANIMATED_ROWS = 16;

function Row({ row, index, isNew, single, color }: {
  row: AppointmentRow;
  index: number;
  isNew: boolean;
  single: boolean;
  color: string;
}) {
  const waiting = row.kind === "REQUEST";
  const cancelled = isCancelled(row);
  const style: CSSProperties | undefined = index < ANIMATED_ROWS ? { animationDelay: `${index * 22}ms` } : undefined;
  return (
    <TableRow
      style={style}
      className={cn(
        "hover:bg-brand-soft",
        index < ANIMATED_ROWS && "appt-row",
        isNew && "appt-row-new",
        waiting && "bg-warning-bg hover:bg-warning-bg",
        cancelled && "text-muted-foreground",
      )}
    >
      <TableCell data-single={single} className={cn(cell, "c-date whitespace-nowrap tabular-nums")}>{formatDate(row.date)}</TableCell>
      <TableCell className={cn(cell, "c-time font-semibold whitespace-nowrap tabular-nums")}>{row.time}</TableCell>
      <TableCell className={cn(cell, "c-name font-medium sm:min-w-44")}>{row.patient_name}</TableCell>
      <TableCell className={cn(cell, "c-doctor whitespace-nowrap")}>
        {row.doctor_name && (
          <span className="inline-flex items-center gap-2">
            <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: color }} />
            {row.doctor_name}
          </span>
        )}
      </TableCell>
      <TableCell className={cn(cell, "c-status whitespace-nowrap")}>
        {waiting ? (
          <Link to="/requests" title="Open Requests" className="inline-block rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/30">
            <Badge kind="pending">
              <span aria-hidden="true" className="appt-pulse size-1.5 rounded-full bg-(--waiting)" />
              {statusLabel(WAITING)}
            </Badge>
          </Link>
        ) : (
          row.status && <Badge kind={cancelled ? "cancelled" : row.status}>{row.status}</Badge>
        )}
      </TableCell>
      <TableCell className={cn(cell, "c-remarks sm:min-w-52")}>{row.remarks}</TableCell>
      <TableCell className={cn(cell, "c-phone whitespace-nowrap tabular-nums")}>{row.phone}</TableCell>
    </TableRow>
  );
}

/** 自动更新之后新来的行（同一段日期里，上次没有的）。第一次读、换日期不算 */
function useNewRows(rangeKey: string, rows: AppointmentRow[] | undefined): Set<string> {
  const seen = useRef<{ range: string; rows: AppointmentRow[]; keys: Set<string>; fresh: Set<string> } | null>(null);
  if (rows && seen.current?.rows !== rows) {
    const old = seen.current?.range === rangeKey ? seen.current.keys : null;
    const keys = new Set(rows.map((r) => r.key));
    seen.current = { range: rangeKey, rows, keys, fresh: new Set(old ? [...keys].filter((k) => !old.has(k)) : []) };
  }
  return seen.current?.fresh ?? new Set();
}

/** 诊所现在几点（分钟，马来西亚时间） */
function clinicMinutes(): number {
  return minutesOf(formatDateTime(new Date().toISOString()).slice(-5));
}

export default function AppointmentsPage() {
  usePageTitle("Appointments");
  const [range, setRange] = useState(() => {
    const today = clinicToday();
    return { from: today, to: today };
  });
  const [backwards, setBackwards] = useState(false); // 日期往回走：从左边滑进来
  const [search, setSearch] = useState("");
  const [doctor, setDoctor] = useState("");
  const [status, setStatus] = useState(ALL);
  const [slot, setSlot] = useState<string | null>(null);
  const [sort, setSort] = useState<Sort>({ key: "date", desc: false });
  const [showAll, setShowAll] = useState(false);
  const { data, error, loading, reload } = useLoad(
    () => api.appointments.list(range.from, range.to),
    [range.from, range.to],
    REFRESH_MS,
  );

  const today = clinicToday();
  const single = range.from === range.to;
  const rangeKey = `${range.from}:${range.to}`;
  const rows = useMemo(() => data?.rows ?? [], [data]);
  const fresh = useNewRows(rangeKey, data?.rows);
  const doctors = useMemo(
    () => [...new Map(rows.filter((r) => r.doctor_id).map((r) => [r.doctor_id, r.doctor_name]))].sort((a, b) => b[0].localeCompare(a[0])),
    [rows],
  );
  // 换了日期，那几天没有这位医生 / 这个状态：按钮还是要在，看得到选了什么
  const doctorOptions = doctor && !doctors.some(([id]) => id === doctor) ? [...doctors, [doctor, doctor] as [string, string]] : doctors;
  const colorAt = (id: string) => {
    const i = doctors.findIndex(([d]) => d === id);
    return i < 0 ? "var(--subtle)" : DOCTOR_COLORS[i % DOCTOR_COLORS.length]!;
  };

  const searched = useMemo(
    () => rows.filter((r) => (!doctor || r.doctor_id === doctor) && matches(r, search)),
    [rows, doctor, search],
  );
  const patients = useMemo(() => searched.filter(isPatient), [searched]);
  const columns = useMemo(() => chartColumns(patients, range.from, range.to), [patients, range.from, range.to]);
  const filtered = useMemo(
    () => (slot ? searched.filter((r) => r.time && timeOf(Math.floor(minutesOf(r.time) / 30) * 30) === slot) : searched),
    [searched, slot],
  );
  const tabs = useMemo(() => statusTabs(rows, filtered), [rows, filtered]);
  const tabOptions = tabs.some((t) => t.value === status) ? tabs : [...tabs, { value: status, label: statusLabel(status), count: 0 }];
  const shown = useMemo(
    () => sortRows(status === ALL ? filtered : filtered.filter((r) => statusOf(r) === status), sort),
    [filtered, status, sort],
  );
  const visible = showAll ? shown : shown.slice(0, FIRST_ROWS);
  const isFiltered = search.trim() !== "" || doctor !== "" || status !== ALL || slot !== null;
  const waiting = patients.filter((r) => r.kind === "REQUEST").length;

  function go(from: string, to: string) {
    if (!from || !to || (from === range.from && to === range.to)) return;
    setBackwards(from < range.from);
    setSlot(null);
    setShowAll(false);
    setRange({ from, to });
  }
  const move = (days: number) => go(addDays(range.from, days), addDays(range.to, days));
  const quick = [
    { value: "today", label: "Today", from: today, to: today },
    { value: "tomorrow", label: "Tomorrow", from: addDays(today, 1), to: addDays(today, 1) },
    { value: "week", label: "Next 7 days", from: today, to: addDays(today, 6) },
    { value: "month", label: "Next 30 days", from: today, to: addDays(today, 29) },
  ];
  const quickNow = quick.find((q) => q.from === range.from && q.to === range.to)?.value ?? null;

  function clearFilters() {
    setSearch("");
    setDoctor("");
    setStatus(ALL);
    setSlot(null);
  }

  const dateInput = "appt-glass-control h-9 w-[150px] rounded-full px-3 max-sm:w-auto max-sm:flex-1 max-sm:text-xs";
  const roundButton =
    "appt-glass-control inline-flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-full transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40";

  return (
    <Page className="max-w-[1600px] gap-4">
      <Hero>
        <div className="flex flex-col gap-4 p-4 sm:p-5">
          <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
            <div className="min-w-0">
              <h1 className="text-sm font-medium text-(--hero-text-2)">Appointments</h1>
              <p key={rangeKey} className={cn("text-[28px] leading-9 font-semibold tracking-tight max-sm:text-[22px] max-sm:leading-7", backwards ? "appt-date-prev" : "appt-date-next")}>
                {single ? formatDate(range.from) : `${formatDate(range.from)} to ${formatDate(range.to)}`}
              </p>
            </div>
            <div className="flex items-center gap-3">
              {data && (
                <span className="text-sm text-(--hero-text-2)">
                  {data.source} · read {formatDateTime(data.read_at)}
                </span>
              )}
              <button type="button" aria-label="Refresh" title="Refresh" disabled={loading} className={roundButton} onClick={reload}>
                <span className={cn("transition-transform duration-500", loading && "animate-spin motion-reduce:animate-none")}>
                  <RefreshIcon />
                </span>
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5">
            <div className="flex items-center gap-1.5">
              <button type="button" aria-label="Previous day" title="Previous day" className={roundButton} onClick={() => move(-1)}>
                <ChevronLeftIcon />
              </button>
              <button type="button" aria-label="Next day" title="Next day" className={roundButton} onClick={() => move(1)}>
                <ChevronRightIcon />
              </button>
            </div>
            <Pills
              role="group"
              label="Dates"
              value={quickNow}
              options={quick.map(({ value, label }) => ({ value, label }))}
              onChange={(v) => {
                const q = quick.find((x) => x.value === v)!;
                go(q.from, q.to);
              }}
              className="appt-glass-control"
              activeClass="bg-primary shadow-sm"
              itemClass="text-foreground data-[on=true]:text-primary-foreground"
            />
            <div className="flex items-center gap-2 text-sm max-sm:w-full">
              <Input
                type="date"
                aria-label="From"
                className={dateInput}
                value={range.from}
                onChange={(e) => e.target.value && go(e.target.value, range.to < e.target.value ? e.target.value : range.to)}
              />
              <span aria-hidden="true">to</span>
              <Input
                type="date"
                aria-label="To"
                className={dateInput}
                value={range.to}
                onChange={(e) => e.target.value && go(range.from > e.target.value ? e.target.value : range.from, e.target.value)}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 xl:grid-cols-[210px_190px_minmax(0,1fr)]">
            <GlassCard>
              <div className="flex h-full flex-col justify-between gap-3">
                <p>
                  <span className="block text-sm text-(--hero-text-2)">Booked in GPiS</span>
                  {data ? <Counter value={patients.length - waiting} fontSize={44} fontWeight={600} padding={2} gap={0} intro /> : <span className="text-[44px] leading-none">–</span>}
                </p>
                <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
                  {doctors.map(([id, name]) => (
                    <span key={id} className="inline-flex items-center gap-1.5">
                      <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: colorAt(id) }} />
                      {name} <span className="font-semibold tabular-nums">{patients.filter((r) => r.kind === "GPIS" && r.doctor_id === id).length}</span>
                    </span>
                  ))}
                </p>
              </div>
            </GlassCard>
            <GlassCard>
              <div className="flex h-full flex-col justify-between gap-3">
                <p>
                  <span className="block text-sm text-(--hero-text-2)">Waiting for clinic</span>
                  {data ? <Counter value={waiting} fontSize={44} fontWeight={600} padding={2} gap={0} intro /> : <span className="text-[44px] leading-none">–</span>}
                </p>
                <p className="flex items-center gap-1.5 text-sm">
                  <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: WAITING_COLOR }} />
                  Not in GPiS yet
                </p>
              </div>
            </GlassCard>
            <GlassCard className="flex min-h-[152px] max-xl:col-span-full">
            {data && (
              <Chart
                key={rangeKey}
                columns={columns}
                single={single}
                layers={[
                  ...doctors.map(([id, name]) => ({ id, label: name, color: colorAt(id) })),
                  ...(patients.some((r) => layerOf(r) === "") ? [{ id: "", label: "No doctor", color: "var(--subtle)" }] : []),
                  { id: WAITING, label: statusLabel(WAITING), color: WAITING_COLOR },
                ]}
                layerOf={layerOf}
                selected={slot}
                now={single && range.from === today ? clinicMinutes() : null}
                onPick={(key) => (single ? setSlot(slot === key ? null : key) : go(key, key))}
              />
            )}
            </GlassCard>
          </div>
        </div>
      </Hero>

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

      <div className="flex flex-wrap items-center gap-2.5">
        <span className="relative block min-w-64 flex-1">
          <SearchIcon className="pointer-events-none absolute top-3 left-3.5 size-4 text-muted-foreground" aria-hidden="true" />
          <Input
            type="search"
            aria-label="Search"
            className={cn("appt-search h-10 rounded-full bg-card pl-10", isFiltered && "pr-28")}
            placeholder="Patient name, phone or remarks"
            autoComplete="off"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {isFiltered && (
            <Button type="button" variant="secondary" size="sm" className="absolute top-1 right-1 rounded-full" onClick={clearFilters}>
              Clear filters
            </Button>
          )}
        </span>
        <Pills
          role="group"
          label="Doctor"
          value={doctor}
          options={[
            { value: "", label: "All doctors" },
            ...doctorOptions.map(([id, name]) => ({ value: id, label: name, color: colorAt(id) })),
          ]}
          onChange={setDoctor}
          className="border bg-card"
          activeClass="bg-brand-soft"
          itemClass="text-text-2 data-[on=true]:text-brand-text"
        />
        <Pills
          role="tablist"
          label="Status"
          value={status}
          options={tabOptions}
          onChange={setStatus}
          className="border bg-card"
          activeClass="bg-primary"
          itemClass="text-text-2 data-[on=true]:text-primary-foreground"
        />
      </div>

      {!data ? (
        loading && <Loading />
      ) : shown.length === 0 ? (
        <Empty>{isFiltered ? "No appointments match these filters." : "No appointments on these dates."}</Empty>
      ) : (
        <div className="appt-table overflow-hidden rounded-2xl border bg-card shadow-sm sm:[&_[data-slot=table-container]]:max-h-[max(380px,calc(100vh-150px))] sm:[&_[data-slot=table-container]]:overflow-auto">
          <Table aria-label="Appointments">
            <TableHeader className="bg-transparent">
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
            <TableBody key={`${rangeKey}|${doctor}|${status}|${slot}|${sort.key}${sort.desc}`}>
              {visible.map((r, i) => (
                <Row key={r.key} row={r} index={i} isNew={fresh.has(r.key)} single={single} color={colorAt(r.doctor_id)} />
              ))}
            </TableBody>
          </Table>
          <div className="flex flex-wrap items-center gap-x-3 border-t bg-muted px-3 py-2 text-sm text-muted-foreground">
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
            <span className="ml-auto">View only. Add and change appointments in GPiS.</span>
          </div>
        </div>
      )}
    </Page>
  );
}
