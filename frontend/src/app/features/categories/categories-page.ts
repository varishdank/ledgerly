import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import {
  CdkDrag,
  CdkDragDrop,
  CdkDragHandle,
  CdkDropList,
  moveItemInArray,
} from '@angular/cdk/drag-drop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { FinanceApi } from '../../core/finance-api';
import { Category, CategoryKind, Tag } from '../../core/models';
import { ToastService } from '../../core/toast.service';

const PALETTE = ['#4F46E5', '#0EA5E9', '#10B981', '#F59E0B', '#F43F5E', '#8B5CF6', '#64748B'];

@Component({
  selector: 'app-categories-page',
  imports: [ReactiveFormsModule, CdkDropList, CdkDrag, CdkDragHandle],
  templateUrl: './categories-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CategoriesPage {
  private readonly api = inject(FinanceApi);
  private readonly toast = inject(ToastService);
  private readonly fb = inject(FormBuilder);

  protected readonly kind = signal<CategoryKind>('expense');
  protected readonly categories = signal<Category[]>([]);
  protected readonly tags = signal<Tag[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly showArchived = signal(false);

  protected readonly formOpen = signal(false);
  protected readonly editingId = signal<string | null>(null);
  protected readonly saving = signal(false);
  protected readonly formError = signal<string | null>(null);
  protected readonly fieldErrors = signal<Record<string, string>>({});
  protected readonly palette = PALETTE;

  protected readonly tagName = signal('');
  protected readonly tagColor = signal(PALETTE[5]);
  protected readonly savingTag = signal(false);

  protected readonly form = this.fb.nonNullable.group({
    name: this.fb.nonNullable.control('', [Validators.required, Validators.maxLength(60)]),
    kind: this.fb.nonNullable.control<CategoryKind>('expense'),
    color: this.fb.nonNullable.control<string>(PALETTE[0]),
  });

  protected readonly visibleCategories = computed(() =>
    this.categories()
      .filter((category) => category.kind === this.kind())
      .filter((category) => this.showArchived() || !category.is_archived),
  );
  protected readonly expenseCount = computed(
    () => this.categories().filter((c) => c.kind === 'expense' && !c.is_archived).length,
  );
  protected readonly incomeCount = computed(
    () => this.categories().filter((c) => c.kind === 'income' && !c.is_archived).length,
  );
  protected readonly archivedCount = computed(
    () => this.categories().filter((c) => c.is_archived).length,
  );

  constructor() {
    void this.load();
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      const [categories, tags] = await Promise.all([
        firstValueFrom(this.api.categories(undefined, true)),
        firstValueFrom(this.api.tags()),
      ]);
      this.categories.set(categories);
      this.tags.set(tags);
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
  }

  protected setKind(kind: CategoryKind): void {
    this.kind.set(kind);
  }

  protected openCreate(): void {
    this.editingId.set(null);
    this.form.reset({ name: '', kind: this.kind(), color: PALETTE[0] });
    this.formError.set(null);
    this.fieldErrors.set({});
    this.formOpen.set(true);
  }

  protected openEdit(category: Category): void {
    this.editingId.set(category.id);
    this.form.reset({
      name: category.name,
      kind: category.kind,
      color: category.color ?? PALETTE[0],
    });
    this.formError.set(null);
    this.fieldErrors.set({});
    this.formOpen.set(true);
  }

  protected closeForm(): void {
    if (this.saving()) {
      return;
    }
    this.formOpen.set(false);
  }

  protected setColor(color: string): void {
    this.form.controls.color.setValue(color);
  }

  protected fieldError(field: string): string | null {
    return this.fieldErrors()[field] ?? null;
  }

  protected async submit(): Promise<void> {
    this.formError.set(null);
    this.fieldErrors.set({});
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const value = this.form.getRawValue();
    this.saving.set(true);
    try {
      const editingId = this.editingId();
      if (editingId) {
        await firstValueFrom(
          this.api.updateCategory(editingId, {
            name: value.name.trim(),
            color: value.color,
          }),
        );
        this.toast.success('Category updated.');
      } else {
        await firstValueFrom(
          this.api.createCategory({
            name: value.name.trim(),
            kind: value.kind,
            color: value.color,
          }),
        );
        this.toast.success('Category created.');
      }
      this.formOpen.set(false);
      await this.load();
    } catch (error) {
      const apiError = error instanceof ApiError ? error : ApiError.from(error);
      this.formError.set(apiError.message);
      this.fieldErrors.set(
        Object.fromEntries(apiError.details.map((detail) => [detail.field, detail.message])),
      );
    } finally {
      this.saving.set(false);
    }
  }

  protected readonly reorderingId = signal<string | null>(null);

  /** Persist a new category order by re-stamping sort_order 10, 20, 30... */
  protected async dropCategory(event: CdkDragDrop<Category[]>): Promise<void> {
    if (event.previousIndex === event.currentIndex) {
      return;
    }
    const visible = [...this.visibleCategories()];
    const dragged = visible[event.previousIndex];
    moveItemInArray(visible, event.previousIndex, event.currentIndex);

    // Splice the new visible order back into the full kind list so any
    // archived categories hidden by the filter keep their relative slots.
    const visibleIds = new Set(visible.map((category) => category.id));
    let visibleIndex = 0;
    const fullOrder = this.categories()
      .filter((category) => category.kind === this.kind())
      .map((category) => (visibleIds.has(category.id) ? visible[visibleIndex++] : category));

    const stamped = fullOrder.map((entry, position) => ({
      ...entry,
      sort_order: (position + 1) * 10,
    }));
    const changes = stamped.filter(
      (entry, position) => entry.sort_order !== fullOrder[position].sort_order,
    );

    // Optimistic update: render the dropped order immediately, otherwise
    // the row snaps back to its old slot until the save round-trip lands.
    const rebuilt: Category[] = [];
    let insertedKindBlock = false;
    for (const category of this.categories()) {
      if (category.kind === this.kind()) {
        if (!insertedKindBlock) {
          rebuilt.push(...stamped);
          insertedKindBlock = true;
        }
      } else {
        rebuilt.push(category);
      }
    }
    this.categories.set(rebuilt);

    this.reorderingId.set(dragged.id);
    try {
      await Promise.all(
        changes.map((entry) =>
          firstValueFrom(this.api.updateCategory(entry.id, { sort_order: entry.sort_order })),
        ),
      );
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.reorderingId.set(null);
    }
  }

  protected async toggleArchive(category: Category): Promise<void> {
    try {
      if (category.is_archived) {
        await firstValueFrom(this.api.unarchiveCategory(category.id));
        this.toast.success(`${category.name} restored.`);
      } else {
        await firstValueFrom(this.api.archiveCategory(category.id));
        this.toast.success(`${category.name} archived.`);
      }
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected onTagInput(event: Event): void {
    this.tagName.set((event.target as HTMLInputElement).value);
  }

  protected setTagColor(color: string): void {
    this.tagColor.set(color);
  }

  protected async addTag(): Promise<void> {
    const name = this.tagName().trim();
    if (!name) {
      return;
    }
    this.savingTag.set(true);
    try {
      await firstValueFrom(this.api.createTag({ name, color: this.tagColor() }));
      this.tagName.set('');
      this.toast.success('Tag created.');
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.savingTag.set(false);
    }
  }

  protected async removeTag(tag: Tag): Promise<void> {
    if (
      !window.confirm(`Delete the tag "#${tag.name}"? It will be removed from every transaction.`)
    ) {
      return;
    }
    try {
      await firstValueFrom(this.api.deleteTag(tag.id));
      this.toast.success('Tag deleted.');
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }
}
