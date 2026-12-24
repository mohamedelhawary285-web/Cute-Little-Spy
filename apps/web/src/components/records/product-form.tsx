'use client'

import { useTranslations } from 'next-intl'
import { useId } from 'react'

import { Icon } from '@/components/ui/icon'
import { saveProduct } from '@/lib/records/actions'

import { Field, FormDialog } from './form-dialog'

export type EditableProduct = {
  id: string
  name: string
  sku: string
  category: string | null
  approved: boolean
}

/** Adds a product to a company, or changes the one it is given. */
export function ProductForm({
  company,
  categories,
  product
}: {
  company: { id: string; name: string }
  /** Suggested while typing; a new one is fine. */
  categories: ReadonlyArray<string>
  product?: EditableProduct
}) {
  const t = useTranslations('Records')
  const suggestions = useId()
  const fieldError = (name: string, errors: Record<string, string>) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined

  return (
    <FormDialog
      look={product ? 'outline' : 'primary'}
      trigger={
        product ? (
          t('product.edit')
        ) : (
          <>
            <Icon name="plus" />
            {t('product.add')}
          </>
        )
      }
      title={product ? t('product.edit') : t('product.add')}
      subtitle={company.name}
      submit={t('product.save')}
      savedText={(sent) => (sent ? t('product.saved') : t('product.savedNotSent'))}
      action={saveProduct}
    >
      {(errors) => (
        <>
          {product ? (
            <input type="hidden" name="id" value={product.id} />
          ) : (
            <input type="hidden" name="company_id" value={company.id} />
          )}
          <Field
            name="name"
            label={t('product.name')}
            dir="auto"
            maxLength={500}
            defaultValue={product?.name}
            error={fieldError('name', errors)}
          />
          <Field
            name="sku"
            label={t('product.sku')}
            dir="auto"
            maxLength={500}
            hint={t('product.skuHint')}
            defaultValue={product?.sku}
            error={fieldError('sku', errors)}
          />
          <Field
            name="category"
            label={t('product.category')}
            optional
            dir="auto"
            maxLength={500}
            list={suggestions}
            defaultValue={product?.category ?? undefined}
            error={fieldError('category', errors)}
          />
          <datalist id={suggestions}>
            {categories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
          {product?.approved ? (
            <Field
              name="reason"
              label={t('reason')}
              optional
              maxLength={2000}
              hint={t('approvedEdit')}
              error={fieldError('reason', errors)}
            />
          ) : null}
        </>
      )}
    </FormDialog>
  )
}
