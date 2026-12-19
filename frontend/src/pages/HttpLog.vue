<template>
  <div class="management-container">
    <e-card class="management-card">
      <template #title>
        <div class="card-header">
          <div class="header-actions">
            <e-input-search
              class="search-input"
              placeholder="搜索操作日志..."
              style="width: 250px; margin-right: 16px"
              @search="onSearch"
            /> 
          </div>
        </div>
      </template>

      <div class="toolbar"> 
        <div class="toolbar-right">
          <e-dropdown>
            <e-button class="toolbar-button">
              <BarsOutlined />
              列设置
            </e-button>
            <template #overlay>
              <e-menu>
                <e-menu-item v-for="column in columns" :key="column.key">
                  <e-checkbox
                    :checked="!hiddenColumns.includes(column.dataIndex)"
                    @change="(e) => toggleColumn(column.dataIndex, e.target.checked)"
                  >
                    {{ column.title }}
                  </e-checkbox>
                </e-menu-item>
              </e-menu>
            </template>
          </e-dropdown>
        </div>
      </div>
      <div class="table-container">
        <e-table
          :columns="visibleColumns"
          :data-source="dataSource"
          :pagination="pagination"
          :scroll="{ x: 1200 }"
          :loading="loading"
          @change="handleTableChange"
          class="my-table"
        > 
        </e-table>
      </div>
    </e-card> 
  </div>
</template>

<script setup>



import { ref, onMounted, computed } from "vue";
import {
  SafetyCertificateOutlined, 
  BarsOutlined,
} from '@/app/ui/icons';
import { message } from '@/app/ui/controls'; 
import { GetHttpLogPageData } from "@/api/log"; 
import { useLogPage } from '@/shared/ui/useLogPage';
// 隐藏的列
const hiddenColumns = ref([]); 
// 计算可见列
const visibleColumns = computed(() => {
  return columns.value.filter(
    (column) => !hiddenColumns.value.includes(column.dataIndex)
  );
});
// 切换列显示/隐藏
const toggleColumn = (dataIndex, visible) => {
  if (visible) {
    hiddenColumns.value = hiddenColumns.value.filter((col) => col !== dataIndex);
  } else {
    hiddenColumns.value.push(dataIndex);
  }
};
// 表格列定义
const columns = ref([
  // {
  //   title: "id",
  //   dataIndex: "id",
  //   key: "id"
  // },
  {
    title: "登录人",
    dataIndex: "userName",
    key: "userName", 
    width: 100
  },
   {
    title: "操作类型",
    dataIndex: "operateType",
    key: "operateType",
    width: 150
  },
  {
    title: "操作备注",
    dataIndex: "operateRemark",
    key: "operateRemark",
    width: 200
  }, 
  {
    title: "IP",
    dataIndex: "ip",
    key: "ip",
    width: 100, ellipsis: true,
  },  {
    title: "设备",
    dataIndex: "device",
    key: "device",
    width: 200,
     ellipsis: true,
  },
  {
    title: "HttpUrl",
    dataIndex: "httpUrl",
    key: "httpUrl",
     ellipsis: true,
  }, {
    title: "请求内容",
    dataIndex: "httpBody",
    key: "httpBody", ellipsis: true,
  },
  {
    title: "请求方法",
    dataIndex: "httpMethod",width: 100,
    key: "httpMethod", ellipsis: true,
  }, {
    title: "请求url不带参数",
    dataIndex: "httpAction",
    key: "httpAction", ellipsis: true,
  }
]);
const { dataSource, loading, pagination, load, onSearch, handleTableChange } = useLogPage(
  GetHttpLogPageData, detail => message.error(`加载操作日志数据失败：${detail}`),
);
onMounted(load);
</script>
