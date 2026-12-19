import { onScopeDispose, ref } from 'vue';

/** 管理日志查询和分页，表格与加载状态由最后一次请求更新。 */
export function useLogPage(fetchPage, reportError) {
  const dataSource = ref([]);
  const loading = ref(false);
  const pagination = ref({
    current: 1,
    pageSize: 10,
    total: 0,
    showSizeChanger: true,
    showQuickJumper: true,
    showTotal: total => `共 ${total} 条记录`,
  });
  let searchKey = '';
  let requestSequence = 0;

  async function load() {
    const ticket = ++requestSequence;
    const { current: pageNum, pageSize } = pagination.value;
    loading.value = true;
    dataSource.value = [];
    try {
      const response = await fetchPage({ pageNum, pageSize, searchKey });
      if (ticket !== requestSequence) return;
      if (response?.code !== 200 || !Array.isArray(response.data?.data)) {
        throw new Error(response?.msg || '查询响应无效');
      }
      dataSource.value = response.data.data.map(item => ({ ...item, key: item.id }));
      pagination.value.total = response.data.total ?? 0;
    } catch (error) {
      if (ticket === requestSequence) reportError(error.message || '未知错误');
    } finally {
      if (ticket === requestSequence) loading.value = false;
    }
  }

  function onSearch(value) {
    searchKey = value;
    pagination.value.current = 1;
    return load();
  }

  function handleTableChange(pager) {
    pagination.value.current = pager.current;
    pagination.value.pageSize = pager.pageSize;
    return load();
  }

  onScopeDispose(() => { requestSequence++; });
  return { dataSource, loading, pagination, load, onSearch, handleTableChange };
}
