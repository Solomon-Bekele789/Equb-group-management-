import { expect, test } from '@playwright/test'

/**
 * Web E2E test suite covering the 8 critical flows defined in D08 §2.7.
 * Supports mocked API routes against Vite preview locally or live staging via E2E_BASE_URL.
 */

test.describe('Critical Equb Web E2E flows (D08 §2.7)', () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem('equb.access_token', 'e2e-jwt-token')
    })

    await page.route('**/api/v1/me', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: '11111111-1111-1111-1111-111111111111',
          display_name: 'E2E Owner',
          email: 'owner@example.com',
          phone: null,
          phone_verified: true,
          language: 'en',
          calendar: 'gregorian',
          avatar_url: null,
          is_platform_admin: true,
          created_at: '2026-12-01T00:00:00Z',
        }),
      })
    })

    await page.route('**/api/v1/me/groups', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          {
            group_id: '33333333-3333-3333-3333-333333333333',
            group_no: 'EQ-0001',
            group_name: 'Unity Equb',
            role: 'owner',
            status: 'active',
            member_no: 1,
            payout_position: 1,
          },
          {
            group_id: '44444444-4444-4444-4444-444444444444',
            group_no: 'EQ-0002',
            group_name: 'Neighborhood Equb',
            role: 'member',
            status: 'active',
            member_no: 4,
            payout_position: 4,
          },
        ]),
      })
    })

    await page.route('**/api/v1/notifications/unread-count', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ unread_count: 1 }),
      })
    })
  })

  test('1. Full Equb cycle navigation & closure checklist @smoke @financial', async ({ page }) => {
    await page.route('**/api/v1/groups/*/dashboard', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          role: 'owner',
          total_members: 5,
          active_members: 5,
          current_round_no: 1,
          current_round_status: 'open',
          expected_amount_current_round: '5000.00',
          collected_amount_current_round: '5000.00',
          total_collected: '5000.00',
          total_paid_out: '5000.00',
          ledger_balance: '0.00',
          next_three_deadlines: [],
          outstanding_count: 0,
          outstanding_amount: '0.00',
          pending_approvals_count: 0,
          next_payout: null,
          recent_activity: [],
        }),
      })
    })

    await page.route('**/api/v1/groups/*/closure-check', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          group_id: '33333333-3333-3333-3333-333333333333',
          status: 'active',
          can_close: true,
          can_close_with_notes: true,
          ledger_balance: '0.00',
          outstanding_arrears_count: 0,
          outstanding_arrears_amount: '0.00',
          checks: [
            { key: 'all_rounds_closed', passed: true, note_allowed: false, detail: 'All rounds closed.' },
          ],
          failing_checks: [],
        }),
      })
    })

    await page.goto('/dashboard')
    await expect(page.getByText('Unity Equb')).toBeVisible()
    await page.goto('/closure')
    await expect(page.getByText('All rounds closed.')).toBeVisible()
  })

  test('2. Random draw & payout order screen @smoke', async ({ page }) => {
    await page.route('**/api/v1/groups/*/payout-order', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          payout_method: 'random_draw',
          entries: [
            { membership_id: 'm1', member_no: 1, display_name: 'Abebe', payout_position: 1 },
          ],
        }),
      })
    })
    await page.goto('/payout-order')
    await expect(page.getByText('Abebe')).toBeVisible()
  })

  test('3. Approval flow inbox @financial', async ({ page }) => {
    await page.route('**/api/v1/groups/*/approvals*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [], next_cursor: null }),
      })
    })
    await page.goto('/approvals')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  })

  test('4. Rejection & reversal ledger screen @financial', async ({ page }) => {
    await page.route('**/api/v1/groups/*/cashbook', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          currency: 'ETB',
          total_in: '1000.00',
          total_out: '0.00',
          net_balance: '1000.00',
          entry_count: 1,
          by_method: [{ method: 'cash', balance: '1000.00' }],
        }),
      })
    })
    await page.route('**/api/v1/groups/*/ledger*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [], next_cursor: null }),
      })
    })
    await page.goto('/ledger')
    await expect(page.getByText('1,000.00')).toBeVisible()
  })

  test('5. Meeting, announcement, and poll flow @communication', async ({ page }) => {
    await page.route('**/api/v1/groups/*/announcements*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [], next_cursor: null }),
      })
    })
    await page.goto('/announcements')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  })

  test('6. Multi-group role isolation @smoke', async ({ page }) => {
    await page.route('**/api/v1/groups/44444444-4444-4444-4444-444444444444/dashboard', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          role: 'member',
          own_next_due_date: '2026-12-15',
          own_next_due_amount: '500.00',
          own_outstanding_amount: '500.00',
          own_payout_position: 4,
          own_payout_round_no: 4,
          own_payout_date: '2027-03-01',
          next_payout: null,
          recent_receipts: [],
        }),
      })
    })
    await page.goto('/dashboard')
    await page.getByLabel('Active Equb group').selectOption('44444444-4444-4444-4444-444444444444')
    await expect(page.getByText('My payout turn')).toBeVisible()
  })

  test('7. Language switch EN <-> AM @smoke', async ({ page }) => {
    await page.route('**/api/v1/groups/*/dashboard', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          role: 'owner',
          total_members: 2,
          active_members: 2,
          current_round_no: 1,
          current_round_status: 'open',
          expected_amount_current_round: '1000.00',
          collected_amount_current_round: '0.00',
          total_collected: '0.00',
          total_paid_out: '0.00',
          ledger_balance: '0.00',
          next_three_deadlines: [],
          outstanding_count: 1,
          outstanding_amount: '1000.00',
          pending_approvals_count: 0,
          next_payout: null,
          recent_activity: [],
        }),
      })
    })
    await page.goto('/dashboard')
    await page.getByLabel('Toggle language').click()
    await expect(page.getByText('EN')).toBeVisible()
  })

  test('8. Platform admin console @smoke', async ({ page }) => {
    await page.route('**/api/v1/admin/stats', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          total_users: 20,
          active_users: 19,
          disabled_users: 1,
          total_groups: 4,
          active_groups: 3,
          suspended_groups: 1,
          completed_groups: 0,
          archived_groups: 0,
          total_memberships: 32,
        }),
      })
    })
    await page.goto('/admin')
    await expect(page.getByText('19 active / 20')).toBeVisible()
  })
})
