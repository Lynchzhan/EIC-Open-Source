import assert from 'node:assert/strict';
import { effectScope } from 'vue';
import { useLogPage } from '../src/shared/ui/useLogPage.js';

const pending = [];
const errors = [];
const scope = effectScope();
const log = scope.run(() => useLogPage(params => new Promise((resolve, reject) => {
  pending.push({ params, resolve, reject });
}), detail => errors.push(detail)));
const response = (id, total) => ({ code: 200, data: { data: [{ id }], total } });

const initial = log.load();
const search = log.onSearch('最新筛选');
assert.deepEqual(pending[1].params, { pageNum: 1, pageSize: 10, searchKey: '最新筛选' });
pending[0].reject(new Error('过期的错误'));
await initial;
assert.equal(log.loading.value, true);
assert.deepEqual(errors, []);
pending[1].resolve(response('match', 37));
await search;

const page = log.handleTableChange({ current: 2, pageSize: 10 });
assert.deepEqual(pending[2].params, { pageNum: 2, pageSize: 10, searchKey: '最新筛选' });
const newest = log.onSearch('另一条筛选');
pending[3].resolve(response('newest', 1));
await newest;
pending[2].resolve(response('stale', 37));
await page;
assert.equal(log.loading.value, false);
assert.equal(log.pagination.value.current, 1);
assert.equal(log.pagination.value.total, 1);
assert.deepEqual(log.dataSource.value, [{ id: 'newest', key: 'newest' }]);

const failed = log.onSearch('失败查询');
pending[4].reject(new Error('当前查询失败'));
await failed;
assert.deepEqual(errors, ['当前查询失败']);
assert.deepEqual(log.dataSource.value, []);

const unmounted = log.load();
scope.stop();
pending[5].resolve(response('unmounted', 1));
await unmounted;
assert.deepEqual(log.dataSource.value, []);
