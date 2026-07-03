import { HttpClient, HttpParams, HttpResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  Account,
  AccountPayload,
  AccountUpdatePayload,
  BudgetItem,
  BudgetResponse,
  BudgetSuggestionsResponse,
  BudgetUpsertPayload,
  Category,
  CategoryKind,
  CategoryPayload,
  ContributionDeleteResponse,
  ContributionPayload,
  DashboardResponse,
  Goal,
  GoalContribution,
  GoalDetail,
  GoalPayload,
  GoalUpdatePayload,
  ImportBatch,
  ImportBatchSummary,
  ImportCommitResponse,
  ImportDetail,
  ImportMappingPayload,
  ImportUndoResponse,
  PresetParams,
  ReportFilters,
  ReportResponse,
  SavedPreset,
  Tag,
  TagPayload,
  Transaction,
  TransactionDeleteResponse,
  TransactionFilters,
  TransactionListResponse,
  TransactionPayload,
} from './models';

@Injectable({ providedIn: 'root' })
export class FinanceApi {
  private readonly http = inject(HttpClient);

  accounts(includeArchived = false): Observable<Account[]> {
    return this.http.get<Account[]>('/api/v1/accounts', {
      params: new HttpParams().set('include_archived', includeArchived),
    });
  }

  createAccount(payload: AccountPayload): Observable<Account> {
    return this.http.post<Account>('/api/v1/accounts', payload);
  }

  updateAccount(id: string, payload: AccountUpdatePayload): Observable<Account> {
    return this.http.patch<Account>(`/api/v1/accounts/${id}`, payload);
  }

  archiveAccount(id: string): Observable<Account> {
    return this.http.post<Account>(`/api/v1/accounts/${id}/archive`, {});
  }

  unarchiveAccount(id: string): Observable<Account> {
    return this.http.post<Account>(`/api/v1/accounts/${id}/unarchive`, {});
  }

  deleteAccount(id: string): Observable<void> {
    return this.http.delete<void>(`/api/v1/accounts/${id}`);
  }

  categories(kind?: CategoryKind, includeArchived = false): Observable<Category[]> {
    let params = new HttpParams().set('include_archived', includeArchived);
    if (kind) {
      params = params.set('kind', kind);
    }
    return this.http.get<Category[]>('/api/v1/categories', { params });
  }

  createCategory(payload: CategoryPayload): Observable<Category> {
    return this.http.post<Category>('/api/v1/categories', payload);
  }

  updateCategory(id: string, payload: Partial<CategoryPayload>): Observable<Category> {
    return this.http.patch<Category>(`/api/v1/categories/${id}`, payload);
  }

  archiveCategory(id: string): Observable<Category> {
    return this.http.post<Category>(`/api/v1/categories/${id}/archive`, {});
  }

  unarchiveCategory(id: string): Observable<Category> {
    return this.http.post<Category>(`/api/v1/categories/${id}/unarchive`, {});
  }

  tags(): Observable<Tag[]> {
    return this.http.get<Tag[]>('/api/v1/tags');
  }

  createTag(payload: TagPayload): Observable<Tag> {
    return this.http.post<Tag>('/api/v1/tags', payload);
  }

  deleteTag(id: string): Observable<void> {
    return this.http.delete<void>(`/api/v1/tags/${id}`);
  }

  transactions(filters: TransactionFilters): Observable<TransactionListResponse> {
    return this.http.get<TransactionListResponse>('/api/v1/transactions', {
      params: this.toParams(filters),
    });
  }

  transaction(id: string): Observable<Transaction> {
    return this.http.get<Transaction>(`/api/v1/transactions/${id}`);
  }

  createTransaction(payload: TransactionPayload): Observable<Transaction> {
    return this.http.post<Transaction>('/api/v1/transactions', payload);
  }

  updateTransaction(id: string, payload: Partial<TransactionPayload>): Observable<Transaction> {
    return this.http.patch<Transaction>(`/api/v1/transactions/${id}`, payload);
  }

  deleteTransaction(id: string): Observable<TransactionDeleteResponse> {
    return this.http.delete<TransactionDeleteResponse>(`/api/v1/transactions/${id}`);
  }

  restoreTransaction(id: string): Observable<Transaction> {
    return this.http.post<Transaction>(`/api/v1/transactions/${id}/restore`, {});
  }

  dashboard(month: string): Observable<DashboardResponse> {
    return this.http.get<DashboardResponse>('/api/v1/analytics/dashboard', {
      params: new HttpParams().set('month', month),
    });
  }

  analyticsReport(filters: ReportFilters): Observable<ReportResponse> {
    return this.http.get<ReportResponse>('/api/v1/analytics/report', {
      params: this.toParams(filters),
    });
  }

  analyticsPresets(): Observable<SavedPreset[]> {
    return this.http.get<SavedPreset[]>('/api/v1/analytics/presets');
  }

  createAnalyticsPreset(name: string, params: PresetParams): Observable<SavedPreset> {
    return this.http.post<SavedPreset>('/api/v1/analytics/presets', { name, params });
  }

  deleteAnalyticsPreset(id: string): Observable<void> {
    return this.http.delete<void>(`/api/v1/analytics/presets/${id}`);
  }

  budgets(month: string): Observable<BudgetResponse> {
    return this.http.get<BudgetResponse>('/api/v1/budgets', {
      params: new HttpParams().set('month', month),
    });
  }

  budgetSuggestions(month: string): Observable<BudgetSuggestionsResponse> {
    return this.http.get<BudgetSuggestionsResponse>('/api/v1/budgets/suggestions', {
      params: new HttpParams().set('month', month),
    });
  }

  upsertBudget(payload: BudgetUpsertPayload): Observable<BudgetItem> {
    return this.http.post<BudgetItem>('/api/v1/budgets', payload);
  }

  deleteBudget(id: string): Observable<void> {
    return this.http.delete<void>(`/api/v1/budgets/${id}`);
  }

  goals(includeArchived = false): Observable<Goal[]> {
    return this.http.get<Goal[]>('/api/v1/goals', {
      params: new HttpParams().set('include_archived', includeArchived),
    });
  }

  goal(id: string): Observable<GoalDetail> {
    return this.http.get<GoalDetail>(`/api/v1/goals/${id}`);
  }

  createGoal(payload: GoalPayload): Observable<GoalDetail> {
    return this.http.post<GoalDetail>('/api/v1/goals', payload);
  }

  updateGoal(id: string, payload: GoalUpdatePayload): Observable<GoalDetail> {
    return this.http.patch<GoalDetail>(`/api/v1/goals/${id}`, payload);
  }

  archiveGoal(id: string): Observable<GoalDetail> {
    return this.http.post<GoalDetail>(`/api/v1/goals/${id}/archive`, {});
  }

  dismissGoalReminder(id: string): Observable<GoalDetail> {
    return this.http.post<GoalDetail>(`/api/v1/goals/${id}/reminder/dismiss`, {});
  }

  deleteGoal(id: string): Observable<void> {
    return this.http.delete<void>(`/api/v1/goals/${id}`);
  }

  addContribution(goalId: string, payload: ContributionPayload): Observable<GoalContribution> {
    return this.http.post<GoalContribution>(`/api/v1/goals/${goalId}/contributions`, payload);
  }

  updateContribution(
    goalId: string,
    contributionId: string,
    payload: Partial<ContributionPayload>,
  ): Observable<GoalContribution> {
    return this.http.patch<GoalContribution>(
      `/api/v1/goals/${goalId}/contributions/${contributionId}`,
      payload,
    );
  }

  deleteContribution(
    goalId: string,
    contributionId: string,
  ): Observable<ContributionDeleteResponse> {
    return this.http.delete<ContributionDeleteResponse>(
      `/api/v1/goals/${goalId}/contributions/${contributionId}`,
    );
  }

  importHistory(): Observable<ImportBatchSummary[]> {
    return this.http.get<ImportBatchSummary[]>('/api/v1/imports');
  }

  importBatch(id: string, page = 1, pageSize = 50): Observable<ImportDetail> {
    return this.http.get<ImportDetail>(`/api/v1/imports/${id}`, {
      params: new HttpParams().set('rows_page', page).set('rows_page_size', pageSize),
    });
  }

  uploadImport(
    file: File,
    accountId: string,
    encoding?: string,
    delimiter?: string,
  ): Observable<ImportBatch> {
    const body = new FormData();
    body.append('file', file);
    body.append('account_id', accountId);
    if (encoding) {
      body.append('encoding', encoding);
    }
    if (delimiter) {
      body.append('delimiter', delimiter);
    }
    return this.http.post<ImportBatch>('/api/v1/imports', body);
  }

  updateImportMapping(id: string, payload: ImportMappingPayload): Observable<ImportBatch> {
    return this.http.put<ImportBatch>(`/api/v1/imports/${id}/mapping`, payload);
  }

  commitImport(id: string): Observable<ImportCommitResponse> {
    return this.http.post<ImportCommitResponse>(`/api/v1/imports/${id}/commit`, {});
  }

  undoImport(id: string): Observable<ImportUndoResponse> {
    return this.http.post<ImportUndoResponse>(`/api/v1/imports/${id}/undo`, {});
  }

  exportTransactionsCsv(filters: TransactionFilters): Observable<HttpResponse<Blob>> {
    const { page: _page, page_size: _pageSize, sort: _sort, ...exportFilters } = filters;
    return this.http.get('/api/v1/exports/transactions.csv', {
      params: this.toParams(exportFilters),
      observe: 'response',
      responseType: 'blob',
    });
  }

  private toParams(filters: TransactionFilters): HttpParams {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value === undefined || value === null || value === '') {
        continue;
      }
      if (Array.isArray(value)) {
        for (const item of value) {
          params = params.append(key, item);
        }
      } else {
        params = params.set(key, String(value));
      }
    }
    return params;
  }
}
