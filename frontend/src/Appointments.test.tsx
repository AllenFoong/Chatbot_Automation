import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { addDays, clinicToday } from "./format";
import { chartColumns, isPatient, matches, smoothPath, sortRows } from "./pages/AppointmentsPage";
import { STAFF, err, fakeApi, ok } from "./test/fakeApi";
import { renderApp } from "./test/render";
import type { AppointmentList, AppointmentRow } from "./types";

const today = clinicToday();
const tomorrow = addDays(today, 1);

function row(key: string, overrides: Partial<AppointmentRow> = {}): AppointmentRow {
  return {
    key,
    kind: "GPIS",
    date: today,
    time: "09:00",
    patient_name: "DEMO PATIENT A",
    doctor_id: "PHANG",
    doctor_name: "PHANG",
    status: "Confirmed",
    remarks: "S+P (P)",
    is_off_day: false,
    phone: "012-000 0001",
    ...overrides,
  };
}

const ROWS = [
  row("gpis-1"),
  row("gpis-2", { time: "10:00", patient_name: "DEMO PATIENT C", doctor_id: "GOH", doctor_name: "GOH", remarks: "OR (G)", phone: "+65 9000 0002" }),
  row("request-7", { kind: "REQUEST", time: "10:30", patient_name: "Demo Kid", status: "PENDING", remarks: "C/UP", phone: "+60120000009" }),
  row("gpis-3", { time: "11:00", patient_name: "DEMO PATIENT B", status: "Canceled" }),
];

const list = (overrides: Partial<AppointmentList> = {}): AppointmentList => ({
  first: today,
  last: today,
  source: "Demo data",
  production: false,
  read_at: "2026-10-08T02:00:00Z",
  rows: ROWS,
  undated_requests: 0,
  ...overrides,
});

const url = (from: string, to: string) => `GET /api/appointments?from=${from}&to=${to}`;
const base = {
  "GET /api/auth/me": ok(STAFF),
  "GET /api/conversations?mode=HUMAN": ok([]),
  "GET /api/requests?to_tell=true": ok([]),
  "GET /api/requests?status=PENDING": ok([]),
};

const names = () =>
  within(screen.getByRole("table", { name: "Appointments" }))
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).getAllByRole("cell")[2]!.textContent);

describe("appointments", () => {
  it("shows today's GPiS appointments and the requests that wait for the clinic", async () => {
    const { calls } = fakeApi({ ...base, [url(today, today)]: ok(list({ undated_requests: 2 })) });
    renderApp("/appointments");
    await screen.findByRole("table", { name: "Appointments" });
    expect(names()).toEqual(["DEMO PATIENT A", "DEMO PATIENT C", "Demo Kid", "DEMO PATIENT B"]);
    const request = screen.getByText("Demo Kid").closest("tr")!;
    expect(within(request).getByRole("link", { name: "Waiting for clinic" })).toHaveAttribute("href", "/requests");
    expect(screen.getByRole("tab", { name: "All 4" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText(/2 waiting request\(s\) have no date yet/)).toBeInTheDocument();
    // 只用来看（1A）：没有新增、修改、删除
    expect(screen.queryByRole("button", { name: /new|edit|delete/i })).not.toBeInTheDocument();
    expect(calls.every((c) => c.method === "GET")).toBe(true);
  });

  it("filters by status, doctor and search without asking the server again", async () => {
    const { calls } = fakeApi({ ...base, [url(today, today)]: ok(list()) });
    renderApp("/appointments");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Confirmed 2" }));
    expect(names()).toEqual(["DEMO PATIENT A", "DEMO PATIENT C"]);
    await user.click(screen.getByRole("button", { name: "GOH" }));
    expect(names()).toEqual(["DEMO PATIENT C"]);
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(names()).toHaveLength(4);
    await user.type(screen.getByLabelText("Search"), "0120000009");
    expect(names()).toEqual(["Demo Kid"]);
    await user.type(screen.getByLabelText("Search"), "zzz");
    expect(screen.getByText("No appointments match these filters.")).toBeInTheDocument();
    expect(calls.filter((c) => c.path.startsWith("/api/appointments"))).toHaveLength(1);
  });

  it("sorts by a column and changes the date", async () => {
    fakeApi({
      ...base,
      [url(today, today)]: ok(list()),
      [url(tomorrow, tomorrow)]: ok(list({ rows: [] })),
    });
    renderApp("/appointments");
    const user = userEvent.setup();
    const patient = await screen.findByRole("button", { name: "Patient" });
    await user.click(patient);
    expect(names()).toEqual(["Demo Kid", "DEMO PATIENT A", "DEMO PATIENT B", "DEMO PATIENT C"]);
    await user.click(patient);
    expect(names()[0]).toBe("DEMO PATIENT C");
    expect(screen.getByRole("columnheader", { name: "Patient" })).toHaveAttribute("aria-sort", "descending");
    await user.click(screen.getByRole("button", { name: "Next day" }));
    expect(await screen.findByText("No appointments on these dates.")).toBeInTheDocument();
    expect(screen.getByLabelText("From")).toHaveValue(tomorrow);
    expect(screen.getByRole("button", { name: "Tomorrow" })).toHaveAttribute("aria-pressed", "true");
  });

  it("draws the first 500 rows of a long list until Show all", async () => {
    const many = Array.from({ length: 501 }, (_, i) => row(`gpis-${i}`));
    fakeApi({ ...base, [url(today, today)]: ok(list({ rows: many })) });
    renderApp("/appointments");
    expect(await screen.findByText("First 500 of 501 rows")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show all" }));
    expect(screen.getByText("501 rows")).toBeInTheDocument();
  });

  it("shows the error when GPiS cannot be read", async () => {
    fakeApi({ ...base, [url(today, today)]: err(503, "Cannot read GPiS. See the server log.") });
    renderApp("/appointments");
    expect(await screen.findByText("Cannot read GPiS. See the server log.")).toBeInTheDocument();
  });
});

describe("matches", () => {
  it("finds a phone number however it is written", () => {
    for (const q of ["0120000001", "012-000", "+60120000001", "60 12-000 0001"]) expect(matches(ROWS[0]!, q)).toBe(true);
    expect(matches(ROWS[1]!, "0120000001")).toBe(false);
    expect(matches(ROWS[1]!, "90000002")).toBe(true);
    expect(matches(ROWS[0]!, "s+p")).toBe(true);
    expect(matches(ROWS[0]!, "-")).toBe(true); // 号码的原文里有 -
  });
});

it("keeps the time order when the sorted column is the same", () => {
  expect(sortRows(ROWS, { key: "doctor_name", desc: false }).map((r) => r.key)).toEqual(["gpis-2", "gpis-1", "request-7", "gpis-3"]);
});

it("adds days across months", () => {
  expect([addDays("2026-10-31", 1), addDays("2026-03-01", -1)]).toEqual(["2026-11-01", "2026-02-28"]);
});

it("shows patients by half hour, and filters the table by a time", async () => {
  fakeApi({ ...base, [url(today, today)]: ok(list()) });
  renderApp("/appointments");
  const user = userEvent.setup();
  const ten = await screen.findByRole("button", { name: "10:00, 1 patient" });
  expect(screen.getByRole("button", { name: "11:00, 0 patients" })).toBeInTheDocument(); // 取消的不算
  await user.click(ten);
  expect(names()).toEqual(["DEMO PATIENT C"]);
  await user.click(ten);
  expect(names()).toHaveLength(4);
});

it("goes to a day from the chart of several days", async () => {
  const end = addDays(today, 6);
  fakeApi({
    ...base,
    [url(today, today)]: ok(list()),
    [url(today, end)]: ok(list({ rows: ROWS.map((r) => ({ ...r, date: tomorrow })) })),
    [url(tomorrow, tomorrow)]: ok(list({ rows: [] })),
  });
  renderApp("/appointments");
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Next 7 days" }));
  await user.click(await screen.findByRole("button", { name: /, 3 patients$/ }));
  expect(screen.getByLabelText("From")).toHaveValue(tomorrow);
  expect(screen.getByLabelText("To")).toHaveValue(tomorrow);
});

it("leaves to-dos and off days out of the chart, and stretches it for early or late times", () => {
  expect([row("a", { time: "00:00" }), row("b", { remarks: "OFF DAY", is_off_day: true }), row("c", { status: "Postpone" }), row("d", { time: null })].some(isPatient)).toBe(false);
  expect(chartColumns([], today, today)).toHaveLength(16);
  const late = chartColumns([row("a", { time: "08:30" }), row("b", { time: "17:15" })], today, today);
  expect([late[0]!.key, late.at(-1)!.key]).toEqual(["08:30", "17:00"]);
  expect(late.at(-1)!.patients).toHaveLength(1);
});

it("draws a smooth line that never goes past the real numbers", () => {
  const path = smoothPath([0, 0, 3, 1, 0].map((y, x) => ({ x, y })));
  const ys = [...path.matchAll(/,(-?[\d.]+)/g)].map((m) => Number(m[1]));
  expect(Math.min(...ys)).toBe(0);
  expect(Math.max(...ys)).toBe(3);
});
