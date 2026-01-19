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

export interface DashboardResponse {
  month: string;
  currency: string;
  period: { from: string; to: string };
  kpis: DashboardKpis;
  cashflow: CashflowPoint[];
  by_category: CategorySpend[];
  generated_at: string;
}
