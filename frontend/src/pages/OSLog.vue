<template>
  <div class="management-container">
    <e-card class="management-card">
      <template #title>
        <div class="card-header">
          <div class="header-actions">
            <e-input-search
              class="search-input"
              placeholder="关键数据变动日志管理..."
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
import { GetOSLogPageData } from "@/api/log"; 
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
    title: "操作时间",
    dataIndex: "createTime",
    key: "createTime", 
    width: 200
  },
   {
    title: "外链表名",
    dataIndex: "table",
    key: "table",
    width: 100
  },
  {
    title: "外链表ID",
    dataIndex: "tableId",
    key: "tableId",
    width: 300
  }, 
  {
    title: "标记",
    dataIndex: "sign",
    key: "sign",
    width: 100, ellipsis: true,
  },  {
    title: "变动内容",
    dataIndex: "content",
    key: "content", 
     ellipsis: true,
     width: 450
  },
  {
    title: "操作人信息",
    dataIndex: "actionUserName",
    key: "actionUserName",
     ellipsis: true,
          width: 100
  }, {
    title: "Ip地址",
    dataIndex: "ipAddress",
    key: "ipAddress", ellipsis: true,width: 100
  },
  {
    title: "设备标记",
    dataIndex: "deviceMark", 
    key: "deviceMark", ellipsis: true,width: 100
  } 
]);
const { dataSource, loading, pagination, load, onSearch, handleTableChange } = useLogPage(
  GetOSLogPageData, detail => message.error(`加载数据变动日志数据失败：${detail}`),
);
onMounted(load);
</script>
