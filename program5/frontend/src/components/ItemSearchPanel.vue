<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import {
  ITEM_CONDITION_LABEL,
  ITEM_STATUS_LABEL,
  ITEM_TYPE_LABEL,
  type ItemCondition,
  type ItemStatus,
  type ItemSummary,
  type ItemType,
} from '@/api/item'
import { metaApi, type Dictionaries } from '@/api/meta'
import {
  PUBLIC_CONDITIONS,
  PUBLIC_STATUSES,
  SEARCH_SORT_LABEL,
  SEARCH_TIME_LABEL,
  searchApi,
  type FacetValue,
  type SearchFacets,
  type SearchQuery,
  type SearchSort,
  type SearchTimeRange,
} from '@/api/search'
import ItemCard from '@/components/ItemCard.vue'
import { formatPrice } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    lockedTypes?: ItemType[]
    heading?: string
    initialKeyword?: string
    showBack?: boolean
  }>(),
  { lockedTypes: () => [], heading: '', initialKeyword: '', showBack: false },
)

const router = useRouter()

const keyword = ref(props.initialKeyword)
const types = ref<ItemType[]>([...props.lockedTypes])
const categoryIds = ref<number[]>([])
const campusId = ref<number | null>(null)
const timeRange = ref<SearchTimeRange | ''>('')
const priceMin = ref('')
const priceMax = ref('')
const conditions = ref<ItemCondition[]>([])
const statuses = ref<ItemStatus[]>([])
const sort = ref<SearchSort>('latest')

const showFilters = ref(false)
const items = ref<ItemSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(false)
const errorMessage = ref('')
const facets = ref<SearchFacets | null>(null)
const dictionaries = ref<Dictionaries>({ campuses: [], categories: [] })

const typeLocked = computed(() => props.lockedTypes.length > 0)
/** 价格与成色只对二手有意义（FR-03-03：对当前类型无意义的选项不展示）。 */
const saleScope = computed(() => !types.value.length || types.value.includes('SALE'))

const sortOptions = computed<SearchSort[]>(() =>
  saleScope.value ? ['latest', 'expiring', 'price_asc', 'price_desc'] : ['latest', 'expiring'],
)

const timeOptions: { value: SearchTimeRange; label: string }[] = (['3d', '7d', '30d'] as SearchTimeRange[]).map(
  (value) => ({ value, label: SEARCH_TIME_LABEL[value] }),
)

const categoryOptions = computed(() => {
  if (!types.value.length) return dictionaries.value.categories
  const scopes = new Set<string>(types.value.includes('SALE') ? ['trade', 'both'] : [])
  if (types.value.some((value) => value !== 'SALE')) {
    scopes.add('lost')
    scopes.add('both')
  }
  return dictionaries.value.categories.filter((category) => scopes.has(category.scope))
})

function facetCount(rows: FacetValue[] | undefined, value: string): number {
  return rows?.find((row) => row.value === value)?.count ?? 0
}

function namedCount(rows: { id: number; count: number }[] | undefined, id: number): number {
  return rows?.find((row) => row.id === id)?.count ?? 0
}

const activeChips = computed(() => {
  const chips: { key: string; label: string; clear: () => void }[] = []
  if (!typeLocked.value) {
    types.value.forEach((value) =>
      chips.push({ key: `type-${value}`, label: ITEM_TYPE_LABEL[value], clear: () => toggleType(value) }),
    )
  }
  categoryIds.value.forEach((id) => {
    const name = dictionaries.value.categories.find((category) => category.id === id)?.name ?? `分类 ${id}`
    chips.push({ key: `cat-${id}`, label: name, clear: () => toggleCategory(id) })
  })
  if (campusId.value !== null) {
    const name = dictionaries.value.campuses.find((campus) => campus.id === campusId.value)?.name ?? '校区'
    chips.push({ key: 'campus', label: name, clear: () => selectCampus(campusId.value as number) })
  }
  if (timeRange.value) {
    chips.push({ key: 'time', label: SEARCH_TIME_LABEL[timeRange.value], clear: () => selectTime(timeRange.value as SearchTimeRange) })
  }
  if (priceMin.value || priceMax.value) {
    const low = priceMin.value ? formatPrice(priceMin.value) : '不限'
    const high = priceMax.value ? formatPrice(priceMax.value) : '不限'
    chips.push({
      key: 'price',
      label: `${low} - ${high}`,
      clear: () => {
        priceMin.value = ''
        priceMax.value = ''
        applyFilters()
      },
    })
  }
  conditions.value.forEach((value) =>
    chips.push({ key: `cond-${value}`, label: ITEM_CONDITION_LABEL[value], clear: () => toggleCondition(value) }),
  )
  statuses.value.forEach((value) =>
    chips.push({ key: `status-${value}`, label: ITEM_STATUS_LABEL[value], clear: () => toggleStatus(value) }),
  )
  return chips
})

const hasFilters = computed(
  () =>
    categoryIds.value.length > 0 ||
    campusId.value !== null ||
    timeRange.value !== '' ||
    priceMin.value !== '' ||
    priceMax.value !== '' ||
    conditions.value.length > 0 ||
    statuses.value.length > 0 ||
    (!typeLocked.value && types.value.length > 0),
)

const hasMore = computed(() => items.value.length < total.value)

function buildQuery(): SearchQuery {
  const query: SearchQuery = {
    q: keyword.value.trim() || undefined,
    type: types.value.length ? types.value.join(',') : undefined,
    category_id: categoryIds.value.length ? categoryIds.value.join(',') : undefined,
    campus_id: campusId.value ?? undefined,
    time_range: timeRange.value || undefined,
    price_min: priceMin.value || undefined,
    price_max: priceMax.value || undefined,
    condition: conditions.value.length ? conditions.value.join(',') : undefined,
    status: statuses.value.length ? statuses.value.join(',') : undefined,
    sort: sort.value,
    page: page.value,
    page_size: pageSize,
  }
  return query
}

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    items.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await searchApi.items(buildQuery())
    items.value = reset ? result.items : [...items.value, ...result.items]
    total.value = result.total
    facets.value = result.facets
    sort.value = result.sort
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  void load(true)
}

function toggle<T>(list: T[], value: T): void {
  const index = list.indexOf(value)
  if (index >= 0) list.splice(index, 1)
  else list.push(value)
}

function toggleType(value: ItemType): void {
  toggle(types.value, value)
  if (!saleScope.value && sort.value.startsWith('price')) sort.value = 'latest'
  applyFilters()
}

function toggleCategory(id: number): void {
  toggle(categoryIds.value, id)
  applyFilters()
}

function selectCampus(id: number): void {
  campusId.value = campusId.value === id ? null : id
  applyFilters()
}

function selectTime(value: SearchTimeRange): void {
  timeRange.value = timeRange.value === value ? '' : value
  applyFilters()
}

function toggleCondition(value: ItemCondition): void {
  toggle(conditions.value, value)
  applyFilters()
}

function toggleStatus(value: ItemStatus): void {
  toggle(statuses.value, value)
  applyFilters()
}

function selectSort(value: SearchSort): void {
  sort.value = value
  applyFilters()
}

function resetFilters(): void {
  if (!typeLocked.value) types.value = [...props.lockedTypes]
  categoryIds.value = []
  campusId.value = null
  timeRange.value = ''
  priceMin.value = ''
  priceMax.value = ''
  conditions.value = []
  statuses.value = []
  sort.value = 'latest'
  applyFilters()
}

function clearAll(): void {
  keyword.value = ''
  resetFilters()
}

function loadMore(): void {
  page.value += 1
  void load(false)
}

watch(
  () => props.initialKeyword,
  (value) => {
    if (value === keyword.value) return
    keyword.value = value
    applyFilters()
  },
)

onMounted(() => {
  void load(true)
  metaApi
    .dictionaries()
    .then((data) => {
      dictionaries.value = data
    })
    .catch(() => {
      // 字典失败不影响列表主流程，筛选区退化为仅按已加载 facets 展示
    })
})
</script>

<template>
  <div class="page">
    <header class="topbar">
      <button v-if="showBack" class="back" type="button" @click="router.back()">‹ 返回</button>
      <form class="search" @submit.prevent="applyFilters">
        <input v-model="keyword" type="search" placeholder="搜物品、地点，如：耳机 东校区" maxlength="50" />
        <button class="submit" type="submit">搜索</button>
      </form>
      <button class="filter-toggle" type="button" :class="{ active: showFilters }" @click="showFilters = !showFilters">
        筛选
      </button>
    </header>

    <div v-if="heading" class="heading">
      <h1>{{ heading }}</h1>
      <span class="total">共 {{ total }} 条</span>
    </div>

    <section v-if="showFilters" class="filters">
      <div v-if="!typeLocked" class="group">
        <p class="label">信息类型</p>
        <div class="chips">
          <button
            v-for="option in (['LOST', 'FOUND', 'SALE'] as ItemType[])"
            :key="option"
            type="button"
            class="chip"
            :class="{ active: types.includes(option) }"
            @click="toggleType(option)"
          >
            {{ ITEM_TYPE_LABEL[option] }}
            <span v-if="facetCount(facets?.type, option)" class="num">{{ facetCount(facets?.type, option) }}</span>
          </button>
        </div>
      </div>

      <div class="group">
        <p class="label">分类</p>
        <div class="chips">
          <button
            v-for="category in categoryOptions"
            :key="category.id"
            type="button"
            class="chip"
            :class="{ active: categoryIds.includes(category.id) }"
            @click="toggleCategory(category.id)"
          >
            {{ category.name }}
            <span v-if="namedCount(facets?.category, category.id)" class="num">
              {{ namedCount(facets?.category, category.id) }}
            </span>
          </button>
          <span v-if="!categoryOptions.length" class="hint">暂无分类</span>
        </div>
      </div>

      <div class="group">
        <p class="label">校区</p>
        <div class="chips">
          <button
            v-for="campus in dictionaries.campuses"
            :key="campus.id"
            type="button"
            class="chip"
            :class="{ active: campusId === campus.id }"
            @click="selectCampus(campus.id)"
          >
            {{ campus.name }}
            <span v-if="namedCount(facets?.campus, campus.id)" class="num">{{ namedCount(facets?.campus, campus.id) }}</span>
          </button>
          <span v-if="!dictionaries.campuses.length" class="hint">暂无校区</span>
        </div>
      </div>

      <div class="group">
        <p class="label">发布时间</p>
        <div class="chips">
          <button
            v-for="option in timeOptions"
            :key="option.value"
            type="button"
            class="chip"
            :class="{ active: timeRange === option.value }"
            @click="selectTime(option.value)"
          >
            {{ option.label }}
          </button>
        </div>
      </div>

      <div v-if="saleScope" class="group">
        <p class="label">价格区间（元）</p>
        <div class="price-row">
          <input v-model="priceMin" type="number" min="0" step="0.01" placeholder="最低价" @change="applyFilters" />
          <span>—</span>
          <input v-model="priceMax" type="number" min="0" step="0.01" placeholder="最高价" @change="applyFilters" />
        </div>
      </div>

      <div v-if="saleScope" class="group">
        <p class="label">成色</p>
        <div class="chips">
          <button
            v-for="condition in PUBLIC_CONDITIONS"
            :key="condition"
            type="button"
            class="chip"
            :class="{ active: conditions.includes(condition) }"
            @click="toggleCondition(condition)"
          >
            {{ ITEM_CONDITION_LABEL[condition] }}
            <span v-if="facetCount(facets?.condition, condition)" class="num">
              {{ facetCount(facets?.condition, condition) }}
            </span>
          </button>
        </div>
      </div>

      <div class="group">
        <p class="label">状态</p>
        <div class="chips">
          <button
            v-for="status in PUBLIC_STATUSES"
            :key="status"
            type="button"
            class="chip"
            :class="{ active: statuses.includes(status) }"
            @click="toggleStatus(status)"
          >
            {{ ITEM_STATUS_LABEL[status] }}
            <span v-if="facetCount(facets?.status, status)" class="num">{{ facetCount(facets?.status, status) }}</span>
          </button>
        </div>
      </div>

      <div class="filter-actions">
        <button type="button" class="ghost" @click="resetFilters">清空条件</button>
        <button type="button" class="confirm" @click="showFilters = false">收起</button>
      </div>
    </section>

    <div v-if="activeChips.length" class="selected">
      <span class="selected-title">已选</span>
      <button v-for="chip in activeChips" :key="chip.key" type="button" class="selected-chip" @click="chip.clear()">
        {{ chip.label }} ×
      </button>
      <button type="button" class="clear" @click="resetFilters">清空</button>
    </div>

    <div class="toolbar">
      <div class="sorts">
        <button
          v-for="option in sortOptions"
          :key="option"
          type="button"
          class="sort"
          :class="{ active: sort === option }"
          @click="selectSort(option)"
        >
          {{ SEARCH_SORT_LABEL[option] }}
        </button>
      </div>
      <span v-if="!heading" class="total">共 {{ total }} 条</span>
    </div>

    <p v-if="errorMessage" class="error">
      {{ errorMessage }}
      <button type="button" class="retry" @click="applyFilters">重试</button>
    </p>

    <ul v-if="items.length" class="list">
      <li v-for="item in items" :key="item.id">
        <ItemCard :item="item" :keyword="keyword.trim()" />
      </li>
    </ul>

    <div v-if="!loading && !items.length && !errorMessage" class="empty">
      <template v-if="keyword.trim()">
        <p class="empty-title">没有找到「{{ keyword.trim() }}」相关的信息</p>
        <p class="empty-desc">可以试试更换关键词，或放宽时间与校区条件。</p>
      </template>
      <template v-else-if="hasFilters">
        <p class="empty-title">当前筛选条件下没有结果</p>
        <p class="empty-desc">逐项取消筛选，或查看全部在售与公示信息。</p>
      </template>
      <template v-else>
        <p class="empty-title">暂时没有公开的信息</p>
        <p class="empty-desc">成为第一个发布者，让全校同学看到。</p>
      </template>
      <div class="empty-actions">
        <button v-if="hasFilters || keyword" type="button" class="ghost" @click="clearAll">清空条件</button>
        <button type="button" class="confirm" @click="router.push('/publish')">去发布</button>
      </div>
    </div>

    <button v-if="hasMore" type="button" class="more" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
    <p v-if="loading && !items.length" class="tip">加载中…</p>
  </div>
</template>

<style scoped>
.page {
  min-height: 100%;
  padding: var(--space-md);
  background: var(--color-bg);
}

.topbar {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
}

.back {
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 14px;
  padding: 0;
}

.search {
  flex: 1;
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  padding: 4px 4px 4px 12px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: 999px;
}

.search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-size: 13px;
  color: var(--color-text);
}

.submit {
  border: none;
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--color-primary);
  color: #fff;
  font-size: 13px;
}

.filter-toggle {
  flex: 0 0 auto;
  padding: 6px 12px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
}

.filter-toggle.active {
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}

.heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: var(--space-sm);
}

.heading h1 {
  margin: 0;
  font-size: 17px;
}

.total {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.filters {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  margin-bottom: var(--space-md);
}

.group + .group {
  margin-top: var(--space-md);
}

.label {
  margin: 0 0 var(--space-xs);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 12px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
}

.chip.active {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-weight: 600;
}

.num {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.price-row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.price-row input {
  flex: 1;
  min-width: 0;
  padding: 6px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 13px;
}

.filter-actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.ghost,
.confirm {
  flex: 1;
  height: 38px;
  border-radius: var(--radius-md);
  font-size: 13px;
}

.ghost {
  border: 1px solid var(--color-border);
  background: var(--color-surface);
  color: var(--color-text);
}

.confirm {
  border: none;
  background: var(--color-primary);
  color: #fff;
}

.selected {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-xs);
  margin-bottom: var(--space-sm);
}

.selected-title {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.selected-chip {
  padding: 3px 10px;
  border: 1px solid var(--color-primary);
  border-radius: 999px;
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 11px;
}

.clear {
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 12px;
  text-decoration: underline;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  margin-bottom: var(--space-sm);
}

.sorts {
  display: flex;
  gap: var(--space-sm);
  overflow-x: auto;
}

.sort {
  flex: 0 0 auto;
  padding: 4px 10px;
  border: none;
  border-radius: 999px;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.sort.active {
  background: var(--color-surface);
  color: var(--color-primary);
  font-weight: 600;
  box-shadow: var(--shadow-card);
}

.error {
  margin: 0 0 var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.retry {
  margin-left: var(--space-sm);
  border: none;
  background: transparent;
  color: var(--color-primary);
  font-size: 13px;
  text-decoration: underline;
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.empty {
  padding: var(--space-xl) var(--space-lg);
  text-align: center;
  background: var(--color-surface);
  border-radius: var(--radius-lg);
}

.empty-title {
  margin: 0 0 var(--space-sm);
  font-size: 14px;
  font-weight: 600;
}

.empty-desc {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

.empty-actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.more {
  width: 100%;
  height: 42px;
  margin-top: var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 14px;
}

.tip {
  margin: var(--space-md) 0;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
}
</style>
