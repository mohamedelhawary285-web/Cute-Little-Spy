/**
 * The words approved in T089 (checklists/design-approvals.md), as [English, Arabic]:
 * what the message files must say. Written here on purpose, never read from them.
 */

type Words = readonly [en: string, ar: string]

/** The filter's groups, in its order. */
export const GROUPS: { key: string; words: Words; actions: Record<string, Words> }[] = [
  {
    key: 'members',
    words: ['Members', 'الأعضاء'],
    actions: {
      'membership.role_changed': ['Changed a member’s role', 'تغيير دور عضو'],
      'membership.removed': ['Removed a member', 'إزالة عضو'],
      'membership.ownership_transferred': ['Handed over ownership', 'نقل الملكية']
    }
  },
  {
    key: 'invitations',
    words: ['Invitations', 'الدعوات'],
    actions: {
      'invitation.created': ['Sent an invitation', 'إرسال دعوة'],
      'invitation.resent': ['Sent an invitation again', 'إعادة إرسال دعوة'],
      'invitation.revoked': ['Revoked an invitation', 'إلغاء دعوة'],
      'invitation.accepted': ['Accepted an invitation', 'قبول دعوة'],
      'invitation.account_requested': [
        'Started creating an account from an invitation',
        'بدء إنشاء حساب من دعوة'
      ],
      'invitation.account_created': ['Created an account from an invitation', 'إنشاء حساب من دعوة'],
      'invitation.addresses_erased': ['Erased old invitation addresses', 'حذف عناوين دعوات قديمة']
    }
  },
  {
    key: 'regions',
    words: ['Regions and assignments', 'المناطق والإسناد'],
    actions: {
      'region.created': ['Added a region', 'إضافة منطقة'],
      'region.updated': ['Edited a region', 'تعديل منطقة'],
      'region.deleted': ['Deleted a region', 'حذف منطقة'],
      'assignment.granted': ['Assigned a region', 'إسناد منطقة'],
      'assignment.revoked': ['Withdrew a region', 'سحب منطقة']
    }
  },
  {
    key: 'records',
    words: ['Records', 'السجلات'],
    actions: {
      'market_data.created': ['Added a record', 'إضافة سجل'],
      'market_data.updated': ['Edited a record', 'تعديل سجل'],
      'market_data.deleted': ['Deleted a record', 'حذف سجل']
    }
  },
  {
    key: 'review',
    words: ['Review', 'المراجعة'],
    actions: {
      'review.submitted': ['Submitted a record for review', 'إرسال سجل للمراجعة'],
      'review.claimed': ['Started a review', 'بدء مراجعة'],
      'review.approved': ['Approved a record', 'اعتماد سجل'],
      'review.auto_approved': ['Approved a record automatically', 'اعتماد سجل تلقائيًا'],
      'review.bulk_approved': ['Approved several records at once', 'اعتماد عدة سجلات معًا'],
      'review.rejected': ['Rejected a record', 'رفض سجل'],
      'review.correction_requested': ['Asked for a correction', 'طلب تصحيح'],
      'review.resubmitted': ['Submitted a corrected record', 'إرسال سجل بعد التصحيح'],
      'review.reopened': ['Opened a review again', 'إعادة فتح مراجعة'],
      'review.approved_edited': ['Edited an approved record', 'تعديل سجل معتمد'],
      'review.deleted_approved': ['Deleted an approved record', 'حذف سجل معتمد']
    }
  },
  {
    key: 'settings',
    words: ['Settings', 'الإعدادات'],
    actions: {
      // T111, waiting for the product owner's check in T098.
      'audit_log.exported': ['Downloaded the activity log', 'تنزيل سجل النشاط'],
      'tenant.settings_changed': ['Changed the team’s settings', 'تغيير إعدادات الفريق'],
      'tenant.auto_approval_changed': ['Changed automatic approval', 'تغيير الاعتماد التلقائي'],
      'mall.created': ['Added a mall', 'إضافة مركز تجاري'],
      'mall.updated': ['Edited a mall', 'تعديل مركز تجاري'],
      'mall.deleted': ['Deleted a mall', 'حذف مركز تجاري'],
      'price_tiers.created': ['Set the price tiers', 'تحديد فئات الأسعار'],
      'price_tiers.updated': ['Changed the price tiers', 'تغيير فئات الأسعار']
    }
  }
]

/** Only the operator's log normally holds these: words, but no place in the filter. */
export const OPERATOR: Record<string, Words> = {
  'tenant.suspended': ['Suspended the team', 'إيقاف الفريق'],
  'session.started': ['Signed in', 'تسجيل الدخول'],
  'session.refused': ['Was refused at sign-in', 'رفض تسجيل دخول'],
  'person.erased': ['Erased a person’s details', 'حذف بيانات شخص'],
  'platform_admin.bootstrapped': ['Set up the first operator', 'إعداد أول مشغّل']
}

/** What an entry is about, by `entity_type`. */
export const KINDS: Record<string, Words> = {
  companies: ['Company', 'شركة'],
  products: ['Product', 'منتج'],
  product_details: ['Product details', 'تفاصيل منتج'],
  prices: ['Price', 'سعر'],
  locations: ['Branch', 'فرع'],
  location_malls: ['Branch and mall', 'فرع ومركز تجاري'],
  campaigns: ['Campaign', 'حملة'],
  promotions: ['Offer', 'عرض'],
  store_images: ['Picture', 'صورة'],
  features: ['Feature', 'ميزة'],
  market_share: ['Market share', 'حصة سوقية'],
  revenue: ['Revenue', 'إيرادات'],
  reviews: ['Customer reviews', 'آراء العملاء'],
  messaging: ['Marketing message', 'رسالة تسويقية'],
  headcount: ['Number of employees', 'عدد الموظفين'],
  fx_rates: ['Exchange rate', 'سعر صرف']
}
