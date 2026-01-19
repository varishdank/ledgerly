import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  Account,
  AccountPayload,
  AccountUpdatePayload,
  Category,
  CategoryKind,
  CategoryPayload,
  DashboardResponse,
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
