import assert from 'node:assert/strict';
import { fetchConversationPage, resolveConversationSelection } from '../src/shared/ui/conversationList.js';

const conversations = Array.from({ length: 201 }, (_, index) => ({ id: index + 1 }));
const fetchPage = async ({ pageNum, pageSize }) => ({
  code: 200,
  data: { data: conversations.slice((pageNum - 1) * pageSize, pageNum * pageSize), total: conversations.length },
});
const first = await fetchConversationPage(fetchPage, 1);
assert.equal(first.pageCount, 2);
assert.equal(first.rows.length, 200);
const second = await fetchConversationPage(fetchPage, 2);
assert.deepEqual(second, { rows: [{ id: 201 }], pageCount: 2 });
assert.deepEqual(resolveConversationSelection(second.rows, 1, '201'), { item: { id: 201 }, select: true });
assert.deepEqual(resolveConversationSelection(second.rows, 1), { item: undefined, select: false });

let respond;
const refresh = fetchConversationPage(() => new Promise(resolve => { respond = resolve; }), 1);
const activeId = '2'; // 新建会话 1 后，用户在列表返回前打开了会话 2。
respond(await fetchPage({ pageNum: 1, pageSize: 200 }));
const { rows } = await refresh;
assert.deepEqual(resolveConversationSelection(rows, activeId, '1', true), { item: { id: 2 }, select: false });
assert.deepEqual(resolveConversationSelection(rows, activeId, '1'), { item: { id: 1 }, select: true });
