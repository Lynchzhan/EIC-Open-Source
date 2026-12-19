// 会话列表每页显示 200 条，与会话查询的既有页面大小一致。
const pageSize = 200;

/** 按页读取会话，返回列表和根据服务端总数计算的页数。 */
export async function fetchConversationPage(fetchPage, page) {
  const response = await fetchPage({ pageNum: page, pageSize });
  const rows = response?.data?.data;
  if (response?.code !== 200 || !Array.isArray(rows)) {
    throw new Error(response?.msg || '获取对话列表失败');
  }
  const total = response.data.total ?? rows.length;
  return { rows, pageCount: Math.max(1, Math.ceil(total / pageSize)) };
}

/** 决定是否根据列表加载结果切换会话，刷新时沿用响应到达时的活动会话。 */
export function resolveConversationSelection(conversations, activeId, preferredId, preserveSelection) {
  const find = id => id == null ? undefined : conversations.find(item => String(item.id) === String(id));
  if (!preserveSelection) {
    const preferred = find(preferredId);
    if (preferred) return { item: preferred, select: true };
    if (!activeId && conversations[0]) return { item: conversations[0], select: true };
  }
  return { item: find(activeId), select: false };
}
