import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { VueWrapper } from '@vue/test-utils'
import SettingsScreen from '@/screens/settings/SettingsScreen.vue'
import HealthScreen from '@/screens/HealthScreen.vue'
import { resetSports } from '@/app/sports'
import { resetNames } from '@/screens/events/eventText'
import { i18n, setLocale } from '@/i18n'
import { flush, mockFetch } from './helpers'
import { axeViolations, follow, mountScreen, setting, settingsDoc, sportWithOdds, status } from './v1'

/**
 * FX-20, the small gaps FX-14b and FX-19 left: Settings › Data shows the followed sports first and the rest
 * under "Other sports"; the retired "keep empty rounds" is gone and "finished matches only" says what it
 * does; Health lists the scheduler's next runs.
 */
const t = i18n.global.t
let w: VueWrapper

const list = <T>(data: T[]) => ({ data, page: { limit: 0, next_cursor: null } })

beforeEach(() => {
  setLocale('en')
  resetSports()
  resetNames()
})
afterEach(() => w?.unmount())

describe('Settings', () => {
  const sportRows = [
    { sport: 'football', enable: [], disable: [], source: 'default', source_name: '', locked: false, writable: true },
    { sport: 'basketball', enable: [], disable: [], source: 'default', source_name: '', locked: false, writable: true },
    { sport: 'tennis', enable: [], disable: [], source: 'default', source_name: '', locked: false, writable: true },
    { sport: 'darts', enable: ['standings'], disable: [], source: 'overrides', source_name: '', locked: false, writable: true },
  ]
  async function open(follows: unknown[], rows = sportRows) {
    const settings = [setting('defaults.slices', ['core']), setting('fetch.only_finished', true), setting('fetch.save_empty_rounds', false)]
    const f = mockFetch({
      'GET /api/v1/settings': { data: settingsDoc(settings, { slices: rows } as never) },
      'GET /api/v1/status': { data: status() },
      'GET /api/v1/sports': list(['football', 'basketball', 'tennis', 'darts'].map((s) => sportWithOdds(s))),
      'GET /api/v1/follows': list(follows),
    })
    ;({ w } = await mountScreen(SettingsScreen, '/settings?tab=data', '/settings'))
    await flush()
    await flush()
    return f
  }

  it('Data: the followed sports (and one with its own saved change) first, the others closed under "Other sports"', async () => {
    await open([follow({ sport: 'football' }), follow({ id: 'team:3', kind: 'team', entity_id: 3, name: 'Fenerbahçe Beko', sport: 'basketball' })])
    const mine = w.find('[data-testid="slice-sports-mine"]')
    expect(mine.findAll('[data-sport]').map((d) => d.attributes('data-sport'))).toEqual(['football', 'basketball', 'darts'])
    const others = w.find('[data-testid="slice-sports-others"]')
    expect(others.element.tagName).toBe('DETAILS')
    expect((others.element as HTMLDetailsElement).open).toBe(false)
    expect(others.find('summary').text()).toContain(t('ui.sliceDefaults.otherSports'))
    expect(others.find('summary').text()).toContain(t('ui.sliceDefaults.sportCount', { n: 1 }))
    expect(others.findAll('[data-sport]').map((d) => d.attributes('data-sport'))).toEqual(['tennis'])
    expect(await axeViolations(w.find('[data-testid="slice-defaults"]').element)).toEqual([])
  })

  it('Data: without follows or changes every sport is under "All sports", closed', async () => {
    await open([], sportRows.slice(0, 3))
    expect(w.find('[data-testid="slice-sports-mine"]').exists()).toBe(false)
    const others = w.find('[data-testid="slice-sports-others"]')
    expect(others.find('summary').text()).toContain(t('ui.sliceDefaults.allSports'))
    expect(others.findAll('[data-sport]')).toHaveLength(4)
  })

  it('the retired "keep empty rounds" is not shown; "finished matches only" says what it affects (FX-26, M3)', async () => {
    await open([])
    expect(w.find('[data-setting="fetch.save_empty_rounds"]').exists()).toBe(false)
    expect(w.text()).not.toContain('Keep empty rounds')
    const onlyFinished = w.find('[data-setting="fetch.only_finished"]')
    expect(onlyFinished.text()).toContain(t('ui.setting.fetch.only_finished'))
    expect(onlyFinished.text()).toContain(t('ui.settingHelp.fetch.only_finished'))
    // it decides which league matches get details, the Overview counts and the old lists; not the Matches screen
    expect(t('ui.settingHelp.fetch.only_finished')).toContain('a league download fetches the details of finished matches only')
    expect(t('ui.settingHelp.fetch.only_finished')).toContain('It does not change the Matches screen')
    setLocale('tr')
    expect(t('ui.setting.fetch.only_finished')).toBe('Lig indirmesinde yalnızca bitmiş maçlar')
    setLocale('en')
  })
})

describe('Health', () => {
  it('lists the next run of every scheduled task, and marks one skipped last time', async () => {
    mockFetch({
      'GET /api/v1/status': {
        data: status({
          capabilities: { parquet: false, sse: true, scheduler: true },
          schedule: {
            enabled: true,
            next_runs: [
              { index: 1, run: 'sync', every: '6h', cron: null, options: { league_id: 17 }, next_run_at_utc: '2099-10-07T06:00:00Z', last_run_at_utc: null, last_job_id: null, last_result: null },
              { index: 2, run: 'backup', every: null, cron: '0 3 * * *', options: {}, next_run_at_utc: '2099-10-08T01:00:00Z', last_run_at_utc: '2026-10-06T01:00:00Z', last_job_id: 'J', last_result: 'skipped_busy' },
              { index: 3, run: 'prune-history', every: '1d', cron: null, options: { older_than: '90d' }, next_run_at_utc: '2099-10-07T00:00:00Z', last_run_at_utc: null, last_job_id: null, last_result: null },
            ],
          },
        } as never),
      },
      'GET /api/v1/tournaments': list([{ id: 17, name: 'Premier League', sport: 'football', category_id: 1, slug: 'pl' }]),
    })
    ;({ w } = await mountScreen(HealthScreen, '/system/health'))
    await flush()
    const card = w.find('[data-testid="health-scheduler"]')
    const runs = card.findAll('[data-task]')
    expect(runs).toHaveLength(3)
    expect(runs[0].text()).toContain(`${t('ui.job.kind.sync')} · Premier League`)
    // the interval in words (FX-24 F37), was "every 6h"
    expect(runs[0].text()).toContain('every 6 hours')
    expect(runs[1].text()).toContain('0 3 * * *')
    expect(runs[1].text()).toContain(t('ui.health.lastResult.skipped_busy'))
    expect(runs[2].text()).toContain(t('ui.job.kind.pruneHistory'))
    expect(card.text()).not.toContain('appear here when the server reports them')
    expect(await axeViolations(card.element)).toEqual([])
  })

  it('a scheduler without tasks says so', async () => {
    mockFetch({ 'GET /api/v1/status': { data: status({ capabilities: { parquet: false, sse: true, scheduler: true }, schedule: { enabled: true, next_runs: [] } } as never) } })
    ;({ w } = await mountScreen(HealthScreen, '/system/health'))
    await flush()
    expect(w.find('[data-testid="scheduler-no-tasks"]').text()).toBe(t('ui.health.noTasks'))
  })
})
