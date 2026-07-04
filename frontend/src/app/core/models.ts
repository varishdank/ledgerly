export interface User {
  id: string;
  email: string;
  display_name: string;
  base_currency: string;
  timezone: string;
  has_financial_data: boolean;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface AccessTokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface RegisterPayload {
  display_name: string;
  email: string;
  password: string;
  base_currency: string;
  timezone: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface UpdateProfilePayload {
  display_name?: string;
  base_currency?: string;
  timezone?: string;
}

export interface FieldError {
  field: string;
  code: string;
  message: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: FieldError[];
    request_id: string;
  };
}

export type AccountType = 'checking' | 'savings' | 'cash' | 'credit_card';
export type CategoryKind = 'income' | 'expense';

export interface Account {
  id: string;
  name: string;
  type: AccountType;
  currency: string;
  opening_balance_minor: number;
  balance_minor: number;
  color: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface AccountPayload {
  name: string;
  type: AccountType;
  opening_balance_minor?: number;
  color?: string | null;
}

export interface AccountUpdatePayload {
  name?: string;
  type?: AccountType;
  color?: string | null;
}

export interface Category {
  id: string;
  name: string;
  kind: CategoryKind;
  color: string | null;
  icon: string | null;
  is_system: boolean;
  is_archived: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface CategoryPayload {
  name: string;
  kind: CategoryKind;
  color?: string | null;
  icon?: string | null;
  sort_order?: number;
}

export interface Tag {
  id: string;
  name: string;
  color: string | null;
  created_at: string;
}

export interface TagPayload {
  name: string;
  color?: string | null;
}

export interface AccountRef {
  id: string;
  name: string;
  type: AccountType;
}

export interface CategoryRef {
  id: string;
  name: string;
  color: string | null;
  is_archived: boolean;
}

export interface TagRef {
  id: string;
  name: string;
  color: string | null;
}

export interface Transaction {
  id: string;
  transaction_date: string;
  kind: CategoryKind;
  amount_minor: number;
  description: string;
  notes: string | null;
  account: AccountRef;
  category: CategoryRef;
  tags: TagRef[];
  created_at: string;
  updated_at: string;
}

export interface TransactionPayload {
  account_id: string;
  category_id: string;
  amount_minor: number;
  transaction_date: string;
  description: string;
  notes?: string | null;
  tag_ids?: string[];
}

export interface TransactionListMeta {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface TransactionTotals {
  count: number;
  income_minor: number;
  expense_minor: number;
  net_minor: number;
}

export interface TransactionListResponse {
  items: Transaction[];
  meta: TransactionListMeta;
  totals: TransactionTotals;
}

export interface TransactionDeleteResponse {
  id: string;
  deleted_at: string;
  undo_expires_at: string;
}

export interface TransactionFilters {
  date_from?: string;
  date_to?: string;
  account_id?: string[];
  category_id?: string[];
  tag_id?: string[];
  kind?: CategoryKind;
  q?: string;
  min_amount_minor?: number;
  max_amount_minor?: number;
  sort?: string;
  page?: number;
  page_size?: number;
}

export interface DashboardDeltas {
  income_pct: number | null;
  expense_pct: number | null;
  net_pct: number | null;
  savings_rate_pp: number | null;
}

export interface DashboardKpis {
  income_minor: number;
  expense_minor: number;
  net_minor: number;
  savings_rate: number | null;
  transaction_count: number;
  deltas: DashboardDeltas;
}

export interface CashflowPoint {
  month: string;
  income_minor: number;
  expense_minor: number;
  net_minor: number;
}

export interface CategorySpend {
  category_id: string;
  name: string;
  color: string | null;
  is_archived: boolean;
  spent_minor: number;
  share: number;
  transaction_count: number;
  average_minor: number;
}

export interface SpendingTrendPoint {
  day: number;
  current_minor: number | null;
  previous_minor: number;
}

export interface DashboardResponse {
  month: string;
  currency: string;
  period: { from: string; to: string };
  kpis: DashboardKpis;
  cashflow: CashflowPoint[];
  spending_trend: SpendingTrendPoint[];
  by_category: CategorySpend[];
  generated_at: string;
}

export interface BudgetItem {
  id: string;
  category_id: string;
  category_name: string;
  category_color: string | null;
  is_archived: boolean;
  limit_minor: number;
  spent_minor: number;
  remaining_minor: number;
  used_pct: number;
  overspent: boolean;
}

export interface BudgetSummary {
  budgeted_minor: number;
  spent_minor: number;
  remaining_minor: number;
}

export interface BudgetResponse {
  month: string;
  currency: string;
  summary: BudgetSummary;
  items: BudgetItem[];
  generated_at: string;
}

export interface BudgetUpsertPayload {
  category_id: string;
  month: string;
  limit_minor: number;
}

export interface BudgetSuggestion {
  category_id: string;
  name: string;
  average_minor: number;
  suggested_limit_minor: number;
  months_considered: number;
}

export interface BudgetSuggestionsResponse {
  month: string;
  items: BudgetSuggestion[];
}

export type GoalState = 'active' | 'achieved' | 'archived';
export type GoalPace = 'achieved' | 'on_track' | 'behind' | 'no_deadline';

export interface GoalContribution {
  id: string;
  amount_minor: number;
  contributed_on: string;
  note: string | null;
  created_at: string;
}

export type GoalCadence = 'weekly' | 'monthly';

export interface Goal {
  id: string;
  name: string;
  target_minor: number;
  contributed_minor: number;
  remaining_minor: number;
  progress: number;
  status: GoalState;
  pace: GoalPace;
  deadline: string | null;
  cadence: GoalCadence | null;
  suggested_contribution_minor: number | null;
  reminder_due: boolean;
  last_contribution_on: string | null;
  note: string | null;
  contribution_count: number;
  created_at: string;
  updated_at: string;
}

export interface GoalDetail extends Goal {
  contributions: GoalContribution[];
}

export interface GoalPayload {
  name: string;
  target_minor: number;
  deadline?: string | null;
  cadence?: GoalCadence | null;
  note?: string | null;
}

export interface GoalUpdatePayload {
  name?: string;
  target_minor?: number;
  deadline?: string | null;
  cadence?: GoalCadence | null;
  note?: string | null;
}

export interface ContributionPayload {
  amount_minor: number;
  contributed_on: string;
  note?: string | null;
}

export interface ContributionDeleteResponse {
  id: string;
  deleted_at: string;
}

export interface ReportRange {
  from: string;
  to: string;
}

export interface ReportSummary {
  income_minor: number;
  expense_minor: number;
  net_minor: number;
  savings_rate: number | null;
  transaction_count: number;
  expense_transaction_count: number;
  income_transaction_count: number;
  average_expense_minor: number;
}

export interface ReportSeriesPoint {
  month: string;
  income_minor: number;
  expense_minor: number;
  net_minor: number;
}

export interface ReportCategory {
  category_id: string;
  name: string;
  color: string | null;
  is_archived: boolean;
  current_minor: number;
  previous_minor: number | null;
  delta_minor: number | null;
  delta_pct: number | null;
  share: number;
  transaction_count: number;
  average_minor: number;
}

export interface ReportResponse {
  range: ReportRange;
  comparison_range: ReportRange | null;
  currency: string;
  summary: ReportSummary;
  series: ReportSeriesPoint[];
  by_category: ReportCategory[];
  top_transactions: TopTransaction[];
  generated_at: string;
}

export interface TopTransaction {
  id: string;
  transaction_date: string;
  description: string;
  amount_minor: number;
  kind: CategoryKind;
  category_name: string;
  account_name: string;
}

export interface ReportFilters {
  date_from: string;
  date_to: string;
  compare?: 'previous_period' | 'previous_month' | 'none';
  account_id?: string[];
  category_id?: string[];
  tag_id?: string[];
  kind?: CategoryKind;
  q?: string;
  min_amount_minor?: number;
  max_amount_minor?: number;
}

export interface PresetParams {
  preset?: string;
  from?: string;
  to?: string;
  account_id?: string[];
  category_id?: string[];
  tag_id?: string[];
  kind?: CategoryKind;
  q?: string;
}

export interface SavedPreset {
  id: string;
  name: string;
  params: PresetParams;
  created_at: string;
  updated_at: string;
}

export type ImportStatus = 'analyzed' | 'mapped' | 'committed' | 'failed';
export type ImportRowStatus = 'valid' | 'invalid' | 'duplicate' | 'imported';
export type ImportDateFormat =
  'MM/DD/YYYY' | 'DD/MM/YYYY' | 'YYYY-MM-DD' | 'MM/DD/YY' | 'YYYY/MM/DD' | 'DD.MM.YYYY';
export type ImportSignConvention = 'signed' | 'debit_credit' | 'negative_is_expense';
export type ImportDecimalSeparator = '.' | ',';

export interface ImportDetected {
  encoding: string;
  delimiter: string;
  has_header: boolean;
  columns: string[];
}

export interface ImportSuggestedMapping {
  date: string | null;
  description: string | null;
  amount: string | null;
  debit: string | null;
  credit: string | null;
  category: string | null;
  date_format: ImportDateFormat;
  decimal_separator: ImportDecimalSeparator;
  sign_convention: ImportSignConvention;
}

export interface ImportMappingPayload extends ImportSuggestedMapping {
  default_category_id?: string | null;
}

export interface ImportRowPreview {
  row_number: number;
  status: ImportRowStatus;
  date: string | null;
  description: string | null;
  amount_minor: number | null;
  kind: 'income' | 'expense' | null;
  category_name: string | null;
  duplicate: boolean;
  errors: { field: string; code: string; message: string }[];
}

export interface ImportRowDetail extends ImportRowPreview {
  raw: Record<string, string>;
  normalized: Record<string, unknown> | null;
}

export interface ImportBatch {
  id: string;
  status: ImportStatus;
  account: { id: string; name: string; type: string };
  filename: string;
  file_sha256: string;
  detected: ImportDetected;
  suggested_mapping: ImportSuggestedMapping;
  mapping: Record<string, unknown> | null;
  row_count: number;
  valid_count: number;
  invalid_count: number;
  duplicate_count: number;
  imported_count: number;
  error_count: number;
  preview: ImportRowPreview[];
  warnings: string[];
  created_at: string;
  committed_at: string | null;
  undone_at: string | null;
}

export interface ImportBatchSummary {
  id: string;
  status: ImportStatus;
  account: { id: string; name: string; type: string };
  filename: string;
  row_count: number;
  imported_count: number;
  duplicate_count: number;
  error_count: number;
  created_at: string;
  committed_at: string | null;
  undone_at: string | null;
}

export interface ImportDetail extends ImportBatch {
  rows: ImportRowDetail[];
  rows_meta: { page: number; page_size: number; total: number; total_pages: number };
}

export interface ImportCommitResponse {
  id: string;
  status: ImportStatus;
  row_count: number;
  imported_count: number;
  duplicate_count: number;
  error_count: number;
  committed_at: string | null;
  undone_at: string | null;
}

export interface ImportUndoResponse {
  id: string;
  status: ImportStatus;
  undone_count: number;
  undone_at: string | null;
}
