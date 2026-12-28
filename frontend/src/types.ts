// API 回传的资料长什么样子：和 backend/app/api/ 里的 Pydantic model 一一对应。
// 后端改了栏位，这里也要改；TypeScript 会指出画面上哪里用到了旧的栏位。
// 日期：date = "2026-10-09"；时间：time = "16:00:00"；时间点：datetime = ISO 8601（有时区）。

export type Role = "ADMIN" | "STAFF";
export type ConversationMode = "BOT" | "HUMAN" | "CLOSED";
export type Sender = "CUSTOMER" | "BOT" | "STAFF";
export type RequestStatus = "PENDING" | "CONFIRMED" | "REJECTED" | "CANCELLED";
/** 发出的消息送到哪一步（Phase 5）：ACCEPTED = WhatsApp 收下了，还没送出 */
export type WaStatus = "ACCEPTED" | "SENT" | "DELIVERED" | "READ" | "FAILED";

// ---------- 登录、员工（app/api/auth.py、staff.py） ----------

export interface StaffMember {
  id: number;
  username: string;
  name: string;
  role: Role;
  active: boolean;
}

export interface StaffIn {
  username: string;
  name: string;
  role: Role;
  password: string;
}

export interface StaffPatch {
  name?: string;
  role?: Role;
  active?: boolean;
  password?: string;
}

// ---------- 对话（app/api/conversations.py） ----------

export interface Message {
  id: number;
  sender: Sender;
  staff_id: number | null;
  body: string;
  wa_status: WaStatus | null;
  wa_error: string | null;
  created_at: string;
}

export interface Conversation {
  id: number;
  wa_phone: string;
  profile_name: string | null;
  mode: ConversationMode;
  assigned_staff_id: number | null;
  assigned_staff_name: string | null;
  handover_reason: string | null;
  created_at: string;
  closed_at: string | null;
  last_message_at: string | null;
  last_message_sender: Sender | null;
  last_message_preview: string | null;
}

export interface ConversationDetail extends Conversation {
  /** WhatsApp 24 小时规则：这个时间之前才能回复（病人最后一条消息 + 24 小时）；病人没发过消息 = null */
  reply_window_ends_at: string | null;
  messages: Message[];
}

// ---------- 预约请求（app/api/requests.py） ----------

export interface AppointmentRequest {
  id: number;
  status: RequestStatus;
  customer_id: number;
  customer_name: string;
  customer_phone: string | null;
  gpis_contact_id: number | null;
  conversation_id: number | null;
  service_code: string;
  service_name: string;
  doctor_id: string | null;
  preferred_date: string | null;
  preferred_slot: string | null;
  duration_minutes: number;
  notes: string | null;
  group_id: string | null;
  gpis_appointment_id: number | null;
  /** 确认时员工点选的 GPiS 预约当时的日期、时间、医生（D71）；确认消息照这个发 */
  confirmed_date: string | null;
  confirmed_slot: string | null;
  confirmed_doctor_id: string | null;
  confirm_message: string | null;
  /** 系统发出确认消息、或员工按 Patient told 的时间；CONFIRMED 而这里是 null = 「要通知」 */
  patient_told_at: string | null;
  /** 按 Patient told 的员工；null = 系统自己发的 */
  patient_told_by: number | null;
  /** 系统为什么没有发确认消息（给员工看） */
  notify_problem: string | null;
  whatsapp_phone: string | null;
  /** 能不能给 Open in WhatsApp（D54 的锁：读 GPiS_Dev 时没有） */
  whatsapp_allowed: boolean;
  handled_by: number | null;
  handled_at: string | null;
  created_at: string;
}

/** GPiS 那一天的一个预约，给员工点选（GET /api/requests/{id}/gpis）。没有 Remarks、号码 */
export interface GpisChoice {
  appointment_id: number;
  date: string;
  time: string;
  doctor_id: string;
  doctor_name: string;
  patient_name: string;
  contact_id: number | null;
  same_patient: boolean;
  same_doctor: boolean;
  same_time: boolean;
  /** 已经确认了别的请求：不能再选 */
  used_by_request_id: number | null;
}

export interface GpisChoices {
  date: string;
  source: string;
  /** 确认后能不能经 WhatsApp 通知病人（读 GPiS_Dev 时不能） */
  can_notify: boolean;
  choices: GpisChoice[];
}

// ---------- 设置（app/api/settings.py） ----------

export interface Doctor {
  id: string;
  display_name: string;
  remark_tag: string | null;
  active: boolean;
}

export interface ScheduleDay {
  weekday: number; // 1 = Monday … 7 = Sunday
  is_working: boolean;
  start_time: string | null;
  last_slot: string | null;
  break_start: string | null;
  break_end: string | null;
}

export interface Service {
  code: string;
  name: string;
  can_be_third: boolean;
  may_need_1h: boolean;
  ai_can_book: boolean;
  treatment_group: string | null;
  active: boolean;
}

export type ServiceIn = Omit<Service, "active">;

export interface Closure {
  closure_date: string;
  reason: string;
}

export interface HolidayImport {
  added: Closure[];
  already_there: number;
}

export interface Leave {
  doctor_id: string;
  leave_date: string;
  reason: string | null;
}

export interface ClinicSettings {
  max_per_slot: number;
  max_per_slot_for_ai: number;
  clinic_contact_id: number;
  /** 自动确认（D71 ②）：只有 ADMIN 能改，默认关 */
  auto_confirm: boolean;
  /** 价目表（D84）：AI 回答价钱照这个；null = 问价钱转员工 */
  price_info: string | null;
}

/** Requests 页面上面那一行（GET /api/requests/auto-confirm） */
export interface AutoConfirmStatus {
  enabled: boolean;
  /** 这台电脑的资料来源可以自动确认（主机的 GPiS 或假资料；GPiS_Dev 不行） */
  runs_here: boolean;
  source: string | null;
  /** 上次成功查 GPiS */
  checked_at: string | null;
  error: string | null;
  in_business_hours: boolean;
  /** 打开了、营业时间，超过 15 分钟没成功查 GPiS */
  stale: boolean;
}

// ---------- 预约提醒（app/api/reminders.py，Phase 5b） ----------

export type PhoneKind = "MY_MOBILE" | "SG_MOBILE" | "OTHER_COUNTRY" | "LANDLINE" | "MISSING";

export interface ReminderLine {
  appointment_ids: number[];
  time: string | null; // "10:00"
  doctor_id: string;
  doctor_name: string;
  patient_name: string;
  status: string | null;
  problems: string[];
}

export type ReminderStatus = "OPENED" | "NOT_SENT";

/** 员工对这条提醒做过什么（后端的 reminders 表） */
export interface ReminderRecord {
  status: ReminderStatus;
  updated_at: string;
  staff_name: string | null;
  /** 按过之后 GPiS 多了 / 少了预约：要再看一次 */
  changed: boolean;
}

/** 发给一个号码的一条提醒（同一天）。没有号码的病人各自一组。 */
export interface ReminderGroup {
  key: string;
  date: string;
  phone: string | null;
  phone_kind: PhoneKind;
  lines: ReminderLine[];
  problems: string[];
  message: string | null;
  /** 能不能显示 Open in WhatsApp（D54：只有读主机的 GPiS，或允许名单里的号码） */
  whatsapp_allowed: boolean;
  /** 这个号码不要提醒（签名表写 NO WA，D55） */
  opted_out: boolean;
  record: ReminderRecord | null;
}

/** 每条提醒消息最后加的一段话（D82，例 Feel free to pay cash）。text 是 null = 不加 */
export interface ReminderNote {
  text: string | null;
  updated_at: string | null;
  staff_name: string | null;
}

export interface ReminderList {
  dates: string[];
  suggested_dates: string[];
  source: string;
  production: boolean;
  read_at: string;
  ready: ReminderGroup[];
  needs_staff: ReminderGroup[];
  not_appointments: { reason: string; count: number }[];
  note: ReminderNote;
}

// ---------- 预约总览（app/api/appointments.py，D86）：只用来看 ----------

export interface AppointmentRow {
  key: string;
  /** REQUEST = 本系统的请求（AI 收到、员工还没确认），不是 GPiS 的预约 */
  kind: "GPIS" | "REQUEST";
  date: string;
  time: string | null; // "10:00"
  patient_name: string;
  doctor_id: string;
  doctor_name: string;
  /** GPiS 的原文（Confirmed、Closed、Canceled …）；请求 = "PENDING" */
  status: string;
  remarks: string;
  /** 医生休息的记录，不是病人（诊所的写法在 backend 的 note-rules.toml） */
  is_off_day: boolean;
  phone: string;
}

export interface AppointmentList {
  first: string;
  last: string;
  source: string;
  production: boolean;
  read_at: string;
  rows: AppointmentRow[];
  /** 没有日期的待确认请求：表格放不进去 */
  undated_requests: number;
}
